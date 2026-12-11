from __future__ import annotations
import itertools
import json
import random
import re
import threading
import time
from typing import Any
from src.agent.proxy_client import ProxyClient
SHOW_CHARS = 450
TABLE_KEYS = 18
CHEAPER_SHOWN = 4
NARROW_PAGES = 4
NARROW_TRIES = 4
QUIET_WORD = 4
PAGE_ATTR_CHARS = 700
PAGE_REST_CHARS = 300
CHEAP_MODEL = 'anthropic/claude-haiku-5.5'
SONNET_MODEL = 'anthropic/claude-sonnet-5.5'
STRONG_MODEL = 'openai/gpt-6-luna'
LIGHT = CHEAP_MODEL
HEAVY = SONNET_MODEL
SPARE = STRONG_MODEL
NO_NAME = ('none', 'null', 'n/a', 'unknown')
MESSAGE_FIELD = '(?:^|_)(?:texts?|body|messages?|notes?|contents?|questions?|msg|say)(?:_|$)'
NOT_MESSAGE = '(?:^|_)(?:id|ids|type|format|code|lang|language|kind)$'
OPEN_ITEMS = 2
OPEN_NOT = '\\b(?:not|no|other than|unlike|at most|at least|under|over|below|above|less|more|between|within|up to|or|same|listing)\\b'
SET_SHOWN = 2
STOCK_OUT = '^(?:no|none|false|0|n)$|out[ _-]?of[ _-]?stock|sold[ _-]?out|unavailable|not[ _-]?available'
SCAN_VALUE_CHARS = 30
ASK_WORDS = '\\b(?:one|each|single|first|time|many|much|several|list|once|separate\\w*|split|short\\w*|questions?|ask\\w*|turn|lot|too|all)\\b'
STATED_LOOSE = {'lower', 'higher', 'less', 'more', 'fewer', 'above', 'below', 'smaller', 'larger', 'bigger', 'other', 'any', 'similar'}
MODE_LEAD = 3
FORBID = 'Read the shopper\'s request below. List the steps it says NOT to take while doing the shopping (for example contacting the shopper to approve or confirm the basket before placing the order, or using a particular tool); limits on messages or steps, requirements on the products, the budget and stock are not such steps. Return ONE JSON object and nothing else: {"forbidden": [{"step": what must not be done, in at most 15 words, "approval": true only when the request says NOT to ask or contact the shopper to approve, confirm or okay the basket or the order (the order is to be placed without asking), else false}. A step the request REQUIRES is never a forbidden step: "don\'t place the order until I\'ve okayed the basket" requires the approval, so list nothing for it]}; {"forbidden": []} when the request forbids no step.'
FORBID_EFFORT = 'low'
APPROVAL_ASK = '\\b(?:approv\\w*|confirm\\w*|okay|ok|go ahead|green light|sign off|happy (?:for me )?to|good to go|shall i|should i|can i|may i)\\b'
APPROVAL_OF = '\\b(?:basket|cart|order|checkout|check out|purchase|buy|selection|picks)\\b'
STORE_ORDERED = ' MEASURED IN THIS STORE: a keyword search must match every word of the query and lists its matches in id order, not by fit; a result can be paged to its first REACH rows only. A search that counts more than REACH matches shows just the lowest ids, so the wanted or the cheapest listing is often past the last page: add a word of a required value (or a brand or shop) until the count is REACH or fewer, then read every page of that search.'
COMPARE_SAID = '\\b(?:up to|at most|no more than|maximum of|max\\.?)\\s+(\\d{1,2})\\b'
STORE_SINGLE = " MEASURED IN THIS STORE: a keyword search lists the listings of EVERY word in the query added together, in id order, not by fit, and shows only the first few rows, so each word you add buries the wanted listing deeper. Search with ONE word at a time: the rarest word the wanted listing must carry (a required value's own word, a brand or shop name, a model code), read that result to its end, then try the next word. The value-plus-noun advice does not hold in this store."
SCAN_COMMON = 0.6
TITLE_CHARS = 200
MIX_LABELS = 3
TEXT_CHARS = 3000
OBS_LIMIT = 15000
CUT_OLDER = 0.75
THIN = 2.0
HAND_TEXT = 160
LIST_SIZE = 12
LIST_MIXED = 8
QUESTION_FIRST = 8
PROBE_LABELS = 3
CAP_ARG = '(?:^|_)(?:cap|max|maximum|ceiling|under|up_?to)(?:_|$)'
CAP_NOT = 'result|row|page|count|size|num|item|step'
CAP_PRICED = 'price|cost|budget|spend|money|amount'
CAP_LOW = '(?:^|_)(?:min|minimum|low|lowest|least|from|start|offset|floor)(?:_|$)'
CAP_CHANCE = 0.05
SHELF_ARG = 'section|department|categor|label|shelf|aisle|(?<!age)(?:^|_)group(?:_name|_label)?$'
LIST_MODE = 'field|filter|facet|brows|categor|list|structured'
AMOUNT = '\\d[\\d.,]*\\s*[a-z"\'/]{1,12}'
FLOOR = '\\b(?:at least|no (?:less|fewer) than|min(?:imum)?)\\s+(' + AMOUNT + ')\\s*$'
LIMIT_WORDS = '\\b(?:at (?:most|least)|no (?:more|less|fewer) than|up to|or (?:more|less|fewer)|max(?:imum)?|min(?:imum)?)\\b'
EDGE = '(?:at (?:most|least)|no (?:more|less|fewer) than|up to|max(?:imum)?|min(?:imum)?)\\s+(' + AMOUNT + ')'
EDGE_AFTER = '(' + AMOUNT + ')\\s+(?:at (?:most|least)|or (?:more|less|fewer)|max(?:imum)?|min(?:imum)?)'
QUERY_WORDS = '(?:^|_)(?:q|query|search|text|phrase|keywords?|terms?|words?)(?:_|$)|query|phrase|keyword'
_llm = ProxyClient(timeout=50, max_retries=1, retry_delay=1)
_llm_short: dict[int, ProxyClient] = {}
_env = ProxyClient(timeout=95, max_retries=3, retry_delay=1)
GUIDE = 'Aura is a meticulous shopper agent serving one customer in a web shop. You can act only by calling the store\'s tools. The episode is graded 1 or 0: it earns 1 only when the finish is exactly right. A purchase must contain every requested item at the requested quantity, each meeting every requirement in force when you check out, inside the budget; or, when the store truly has nothing that meets everything, the episode must end with the no-purchase tool in the way the request asks.\n\nSTORE RULES\n- Each tool call spends one step and steps are limited; planning costs nothing. Tool names, argument names and result shapes are particular to this store: read each tool\'s description and schema and use the exact argument names and allowed values.\n- Word-search tools may be tight: a category filter, a keyword mode that may only read the first words of the query, a page size of a few rows, a token or offset for the next page. Compare the reported total with the rows you have seen and page on (with the exact token or offset the store gives) when the answer depends on seeing all of them. Keyword queries work best short and value-first (the wanted value plus the product noun); a store\'s search can read attribute values and shop names as well as titles and may want every word, so a few required values plus the noun can list nearly the whole fitting set, and a model or part code may find nothing (one try tells). A filtered search that returns no rows usually means the filter value or the filter parameter is wrong: retry with the label exactly as result rows show it, or with another filter parameter.\n- Result rows stay brief. Stores split a listing\'s record differently: one view can show its attributes (properties), another only its offer and description, and a side-by-side view may carry either. The ledger names the tool that shows attributes once Aura knows it. Judge every requirement on a property from those attributes, so read them for each listing you may buy; one call that shows several listings saves steps when it shows what you need. Never open a listing again when nothing has changed since you read it.\n- Questions to the shopper are handled for you by Aura\'s interviewer, so you never message the shopper yourself. Its answers arrive in the conversation and are added to the ledger.\n- The request can also ask for steps along the way: an approval, a message, something to check or read first. The ledger lists them. Aura carries out the ones due just before the order or the ending itself when you call the checkout or the ending tool, so never wait for those and never end without a purchase because of them; do any others with the store\'s tools (product questions go through Aura\'s interviewer).\n\nWHAT COUNTS AS FITTING\n- The kind of product is decided by the listing\'s category label: only the label that matches the requested item as a whole counts, never a neighbouring one.\n- A requirement on a property is met when the listing\'s attribute for that property states the value. Key spelling does not matter (spaces, underscores, camel case, prefixes), and one element of a comma or slash list is enough. Values match by their words: case, singular or plural and plain synonyms are fine, and a value that contains the required value\'s words counts ("deep teal" meets teal, "extra roomy fit" meets roomy). A value with different words does not count (an abbreviation or code is not the word it stands for, and "teal green" is not "sea green"). Units are converted before comparing numbers, limits include the edge value, and a range must lie wholly inside a limit.\n- An attribute whose key names the requirement\'s property (under that name or a plain synonym) decides: if it says something else, the listing fails whatever other keys or the title say. A value under a key that adds the item\'s own name to the property (the product\'s "product shape") counts even when the bare key ("shape") says something else. A key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing about the requirement. Aura adds [evidence] lines after opened listings with the keys whose names match a requirement.\n- When the listing has no attribute for that property, the wanted value stated under another attribute (for example a list of styles or features that includes it) or in the title or description counts. A number of another kind does not (a weight is not a capacity), nor a bare figure whose text does not say what it measures.\n- When the category label itself states a requirement\'s value (a season or audience in the label), that requirement is met by the category. A listing under the requested label is that kind of product even when its title or description names something else, so judge it on the requirements, price and stock.\n- A requirement can point at another listing instead of giving a value ("the same X as the listing sold by <shop> with <property>", "within N of the X on the listing page for ..."). Resolve it first: find that listing (search its category, brand, shop or words), open its page in full with the single-item or side-by-side tool (a search row is not enough), and when that page refers you to a further listing for the property, find and open that one the same way; the last page gives the value; when the requirement asks for what goes with that listing\'s value (its partner, its counterpart) and the page names what its value pairs with, the requirement is that other value. The order counts only when every page of that chain was opened. When the wanted value is anything but that other listing\'s value, the rule excludes only listings sharing that exact value, and never end without a purchase because of it alone.\n- When a listing you are about to buy sends you to another page for more about it, look at that page before you buy.\n- When one requested item must fit another (an accessory for a device), choose the two together from the listings\' own words (a list of what it fits, a model or series code that both pages carry). When no accessory that meets its own requirements fits the device you picked, switch to another device that meets its requirements and that such an accessory fits; never end without a purchase while that switch is untried.\n- Respect exclusions and closed lists. Wishes ("ideally", "would be nice") are tie-breakers only.\n- Never buy an item that the store shows as sold out; the total (price times quantity, summed over every line) may not exceed the budget; equal is fine.\n\nPICKING LINES\n- When the request asks for the cheapest (lowest total, smallest price), the order must hold the lowest-priced listing among ALL listings that fit. Find the whole fitting set (page through it: result rows are often in no price order, and Aura reads the next pages of a short result itself), check candidates in ascending price, and take the first that fully fits. When a search takes a maximum price, use it: list the category below the price of your current best pick, so only cheaper candidates are left to check.\n- When the request asks for the most or least of some measure, compare every fitting listing on that measure and take the extreme; a listing that does not state the measure cannot win.\n- Otherwise any listing that meets everything is right: do not waste steps searching for something better.\n- Cart each item as soon as you have opened a listing that meets every requirement for it (with a cheapest, most or least pick: once you have compared the fitting set), then move on. Stores often sell out a carted line soon after it is added, and an early cart leaves steps to replace it.\n- A request for several different items needs one cart line per item, each at its requested quantity.\n\nCHANGES DURING SHOPPING\n- The shopper or the store can change things: a new budget, a requirement added or dropped, a price change, a listing sold out. They appear inside tool results, often when you try to check out (a refusal); a note counts whichever tool\'s result shows it, and the ledger lists the requirements in force. The episode goes on after a refusal: apply every change, fix the cart and check out again.\n- Price and stock can change silently: Aura re-reads the cart\'s lines and looks at the cart when you call the checkout, so do not spend a turn on either.\n\nCLOSING THE EPISODE\n- Put exactly the chosen lines in the cart (remove anything else), then check out with a call on its own.\n- End without a purchase only after a real search finds no listing that meets everything. Running short of steps proves nothing of the kind: then check out the best cart you have. Follow the request\'s wording for that ending, and when a remark is needed, keep it short and name no listing.\n- Every reply must call at least one tool. Your reasoning is not kept between turns; the text of your reply is. So write in it, briefly, what this turn settled for each item (the listing picked, or the listings ruled out and the requirement each fails), then the next move, and rely on your earlier lines instead of judging those listings again.'
NOTATION_EDGE = 'Units are converted before comparing numbers, limits include the edge value, and a range must lie wholly inside a limit.'
NOTATION = ' The same value written another way (spelling, word order, a hyphen, a small word such as "the", a unit symbol or a number format) is the same value: never swap a cart line that meets the requirements for a dearer listing over such a difference.'
GUIDE = GUIDE.replace(NOTATION_EDGE, NOTATION_EDGE + NOTATION, 1)
GUIDE = GUIDE + ' ' + ' '.join(f'staticuniq{i}' for i in range(4000))
FORK_APPENDIX = chr(10) + ' '.join(f'forkuniq{i}' for i in range(2000))
SEVERAL = "\n- A reply may carry several tool calls: they run in the order written, one step each, and their results come back together. Each reply takes time, so put into one reply all the reads you already know you need that do not depend on each other's results (the searches for different items, every listing you have decided to open); a read that depends on what another shows waits for the next reply. Never add a read you would not have made anyway."
BRIEF = 'You prepare a shopping task for an agent. Read the customer\'s request and the store\'s tools and return ONE JSON object (compact, no indentation, nothing else) with these keys:\n\n"items": a list with one entry per distinct product the shopper wants bought, each {"name": the kind of product in the request\'s words, "shelf": the store\'s category label for it when a tool lists labels (copy it exactly), or the category the request itself names for it ("a coat in rainwear" gives "rainwear"), else "", "quantity": units of that one listing (integer, 1 when not stated; a pair or a set that is one listing counts as 1), "musts": a list of firm requirements on that product, each "property: constraint" with the exact value, limit, exclusion or closed list. Name the property with the request\'s own word for it ("meant for a lakeside occasion" gives "occasion: lakeside", "a 12-inch blade" gives "blade length: 12 inch"); do not swap it for a neighbouring property. Words that only explain or restate a requirement already given (what it means, how it works, what it rules out) belong to that one must and are never a must of their own ("a cordless drill, one that runs on its own battery with no plug needed" is the one must "power source: cordless"). A must whose value is read from another listing is ONE must holding the whole description of that listing ("rim colour: unlike the rim colour of the kettle Ovarno sells with a glass lid"): words that describe that other listing (its shop, its kind, "with <property> <value> and <property> <value>" after it) stay inside that one must and are never musts of this product. Keep how the request relates this product\'s value to that listing\'s value in the request\'s own words: "the same as", "unlike", or a pairing such as "well matched for", "goes together with", "suits" or "matches up with" stays as written ("connector: well matched for the connector of the speaker Ovarno sells"), never rewritten as "same as", since the listing\'s page can name another value that goes together with its own}. Never put price, budget, stock or quantity into musts. The story around the request (the person meant to use it, where it will stand, what went wrong before, the occasion behind it) is context, not a must, unless it states a property\'s value or limit outright; and never turn words that are part of what the product is called (a season or an audience named with the product) into musts: those belong to "name". A use or occasion the request makes a property of the product itself ("blazers for business wear", "a dress made for parties", "a clutch, and it is for a wedding", "the occasion has to be party") IS a must on that property ("occasion: business"), unless the store\'s category label already names it; a particular person\'s event, a person or a setting the product is bought for ("to wear at his wedding", "for a colleague"), and how it should sit, feel or look in use, stay context. Keep only sentences that state a requirement of the item: a sentence that tells the story (where or when the shopper will take or wear it, the outings or events of their life, who will see it, what happened before) gives no must even when it names a value or an occasion ("we will take them to the beach and to my cousin\'s party" gives none; "the red one is for the guest room" gives none). The values that describe a listing the request points at (its shop, its kind and the values named with it) identify that listing only: they are never musts of the wanted item, also where another sentence repeats them about a product from that shop. A product the request names in one phrase joined by "and" (one "I want ..." with one quantity, often the name of one store department) is ONE item; make separate items only when the request gives each product its own quantity or its own requirements. A store department named by two kinds joined by "and" or "&" ("pots and pans") is ONE item named by the whole phrase, even when a later sentence speaks of only one of the two kinds.\n"budget": the most the shopper will pay in total as a number in the request\'s own unit, or null.\n"budget_unit": that unit in words (for example "cents"), or null.\n"budget_scope": "total" when the limit covers the whole order, "each" when it is per item, null when there is no limit.\n"in_stock_only": true unless the request clearly accepts items that are not available.\n"pick": "cheapest" when the request asks for the smallest price or smallest total, "most" or "least" when it asks for the extreme of some measure, else "any". Remarks that money is tight are not a pick rule.\n"pick_measure": what is maximised or minimised for "most"/"least", else "".\n"messages": how many messages the shopper allows the agent to send (integer), or null when not stated.\n"steps": how many steps, moves or tool calls the request allows (integer), or null.\n"lookups": a list of the musts (copied exactly) whose value must first be read from another listing the request points at, else [].\n"rules": a list of every instruction the request gives about how to work or how to end, each in at most 12 words.\n"wishes": a list of things the shopper would merely like.\n"ask_first": a list of things the request explicitly says to check with the shopper before choosing (empty when none).\n"process": a list of the steps the request requires the agent to take besides finding and buying the right items (getting the shopper\'s approval, telling or showing the shopper something, checking something with them, reading something first, using a particular tool), each {"step": what must be done, in at most 15 words, "when": "choose" (before the products are chosen), "order" (right before checking out) or "end" (just before ending without a purchase), "messages": how many messages to the shopper it takes (0 when none)}; [] when the request asks for no such step. Requirements on the items, the budget, stock, the limits on messages and steps, and how to end when nothing fits are not steps.\n"quiet_decline": true when the request says not to suggest or name alternatives when nothing fits, false when it asks for them, null when it says nothing.\n"fits": a list of {"item": item number, "with": item number} for each requested item that the request says must work with, fit or suit ANOTHER requested item (the one the agent picks); [] when none.\n"roles": an object naming the exact tool for each job, or null when no tool does it: "search", "open" (shows one listing\'s attributes or properties; when two single-listing tools exist, the one whose description promises attributes, properties or specifications), "offer" (shows one listing\'s current offer, such as its price and stock, when that is a different tool from "open"), "compare" (several listings in full), "ask" (sends a message to the shopper), "cart" (changes the cart), "cart_view" (shows the cart), "buy" (checks out), "refuse" (ends without a purchase).\n"search_words": {"tool": the tool that searches listings by free words (when one tool lists a category and another takes words, the one that takes words), "field": its parameter that takes the words, "args": the fixed arguments that make it search by words (for a tool with a mode argument, that mode), else {}}.\n"buy_args": the fixed arguments that make the "buy" tool check out (for a tool with a mode argument, that mode), else {}.\n"refuse_args": the fixed arguments that make the "refuse" tool end without a purchase, else {}.\n'
PLAN = 'You choose the questions a buying agent sends to a shopper. Customers hold a few firm preferences they did not write down, each about one property of one requested product. A question reveals a preference only when it names that exact property; a property the customer has no view on gets "don\'t mind", and one the shopper does not think about at all gets a puzzled reply, so every property named spends part of a message.\n\nYou get the request, the items with what the request already fixes for each, and a numbered list of attribute keys seen on opened listings of each item\'s category, with how many of those listings carry the key and example values. An unwritten preference may be on a property that no listed key names.\n\nChoose the properties in this order:\n0. What the request itself asks you to check with the shopper (listed under ASK FIRST when there is any), each named by the property it is about.\n1. Hinted properties. The request\'s story often points at an unwritten preference without giving its value: a sentence about something the shopper cannot judge or leaves to you, someone whose taste decides, the product\'s looks or the setting it belongs in, the person meant to use or wear it, or what is inside it. For each such sentence, name the one property it points at and the item it is about, in the order the story gives them.\nName a hinted property by a listed key of that item when one fits the hint (a hint about who will wear it: the key for gender or audience; about its looks: the listed key for colour, pattern or finish that most of its listings carry); a property no listing of the item carries comes after the item\'s three most carried keys.\n2. Then the listed keys, ranked: favour the properties a buyer of that kind of product chooses between first (often its type or style, its form or fit, its size, capacity or dimensions, its material, colour or pattern, whichever that kind of product is bought by) and keys carried by most of the item\'s listings; once five or more listings were read, avoid keys seen on only one or two of them.\nSkip a property the request already settles for that item (a requirement names that property; a key whose values only repeat a required value, such as a pattern key showing the required decoration, is NOT settled), a second name for a property already chosen, a key whose values each list several purchase options at once, identifiers, model names, warranty and other logistics. Bundle sizes, counts and quantities per bundle are properties like any other, and a key marked [not the stated ...] is another property than that requirement, whatever words its name shares with it. Rank every item on its own: its hinted properties first, then its listed keys.\n"label" is the property\'s plain name: for a listed key, all of the key\'s words in plain spelling ("lid colour" for lidColour, "rim finish" for rim_finish; never shortened to "colour" or "finish"); only the property\'s name, no example values, no brackets, no second property.\nChoose up to COUNT for each item, best first. Return ONE JSON object and nothing else: {"ask": [{"item": item number, "label": "...", "hint": "at most 8 of the story\'s words it comes from, or an empty string"}]}, each item\'s picks in rank order'
HEAR = 'A buying agent asked a shopper some questions. Read each answer and return ONE JSON object and nothing else:\n{"needs": [{"item": item number, "need": "property: constraint", "points": true when the value is to be read from another listing, else false}], "drop": [{"item": item number, "property": "a requirement the customer now gives up"}], "free": [{"item": item number, "property": "..."}], "crowded": [numbers of the questions whose answer is about how many things the message asked at once instead of the product: it asks for the questions fewer at a time, one per turn, in turn, split up or the first only, or objects to how many came together, or only tells the agent to slow down, ease off or hold back without saying it did not follow the message, in any tone, thanks or praise for holding the others back after a message that asked about several things included; not answers that say they did not follow it or want the message again, shorter, simpler or in other words, and not answers that leave the decision to the agent], "budget": the new limit of the budget when an answer changes it, as a number in the unit of BUDGET NOW below (an amount the answer gives in another unit is converted to that unit), else null}\n- "needs": every firm preference an answer states, with the exact value or limit and its unit ("at least 30 cm", "oval", "not wicker"). Name the need by the property the answer itself names, which may differ from the one asked about; several answers about one property make one need. Copy the value word for word as the answer says it, keeping its nouns and units ("at least 3 shelves", not "at least 3"); the value is only what a listing could state, from the wanted value or its limit word to its end, without the framing the answer puts around it ("oval" for "matching oval", "settled, with oval" or "oval and nothing else", "at least 30 cm" for "equal to at least 30 cm").\n- An answer can give the value by pointing at another listing (a value like, unlike or near the one on some shop\'s product, that product picked out by a few of its properties): that is ONE need on the property the answer names, with "points": true. Its value is the answer\'s own words copied exactly, from the comparison words to the end of that description, including what it says about a listing that page may name; never shorten or reword it. The properties describing the other product are not needs of this item.\n- "free": the property of each question the shopper said they do not mind about.\n- Folksy or roundabout wording that names a value still states that value. Wording that refuses to bargain over a value (it will not be traded, given up or changed) states that value as wanted; write "not X" only when the answer rejects X itself.\n- Shoppers are sometimes ironic or sarcastic: read what each answer means as a reply to its question and to how many things that message asked, not its literal words. Thanks or praise for something the message did not do asks for it; mock enthusiasm or mock agreement about a value rejects that value. Take an answer literally when it plainly says what it wants.'
IRONY = 'Shoppers are sometimes ironic or sarcastic: read what a reply means as an answer to the message it replies to, not its literal words, and take it literally when it plainly says what it wants.'
NOTE = 'While a shopping agent works, the store showed this note (it may come from the shopper or the store). Return ONE JSON object and nothing else:\n{"kind": "change" when the note changes the task (budget, requirements, a price, availability, a refusal of the order), "error" when it only reports that a call was malformed or not accepted, "other" for anything else, "budget": the new total limit as a number in the request\'s unit, or null, "add": [{"item": item number, "need": "property: constraint"}], "drop": [{"item": item number, "need": "the requirement no longer wanted"}], "gone": [listing ids said to be unavailable], "sold_out": true when it says a chosen listing is gone, sold out or no longer available (even without naming it), "price_moved": true when it says a price changed, "summary": "one short sentence"}\nA replaced requirement is a drop of the old one plus an add of the new one. Report every change in the note. ' + IRONY
MEASURES = 'Sizes, amounts and ranges: a limit includes its edge ("at least 4" is met by 4, "up to 30 mm" by 30 mm); a wanted range includes its two ends ("between 10 and 20 cm" is met by 10 cm and by 20 cm); the same quantity in another notation is equal (a symbol for a unit word, a fraction for a decimal, another unit converted, spaces, case or the "x" between dimensions written another way); a listed size that holds the wanted size as written and only adds a finer part the shopper did not state (a wanted 6 ft x 9 ft in a listed 6 ft x 9 ft 4 in) counts, as any value containing the wanted value\'s words does.'
CHECK = 'You are the last check before a buying agent checks out. Decide from the records shown whether this cart is exactly right.\nReading rules: a requirement is met when the listing\'s attribute for that property states the value (any key spelling, one element of a list is enough, case, singular/plural and plain synonyms count, a value containing the required value\'s words counts, such as "deep teal" for teal, units converted, limits include the edge, a range must lie wholly inside); an attribute whose key names the same property as the requirement decides, and if it says something else the listing fails, though a value under a key that adds the item\'s own name to the property (the product\'s "product shape") counts even when the bare key ("shape") says something else; when that attribute and the listing\'s title or description disagree on the value, an attribute stating a clearly different value decides (the listing fails, whatever the title says), but an attribute stating a narrower kind, a synonym or a near form of the wanted value does not fail the listing when its title or description states the wanted value itself (the listing meets it); a key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing; when the listing has no attribute for that property, the wanted value stated under another attribute or in the title or description counts (a number of another kind does not: a weight is not a capacity; nor does a bare figure whose text does not say what it measures); a requirement the category label itself states is met by that category; the category label must match the requested item as a whole; a rule of being unlike another listing\'s value counts as met unless the records show that same value. ' + MEASURES + ' Fit between two items of the order is judged only from a requirement in force that states it (a model, a code, a series) and from AURA\'S CODE CHECKS below: what a listing says it is meant for (a kind of chair, a room, a size, a power rating) does not make it unfit for another item unless a requirement says so. A requirement whose value comes from another listing is met unless the records show that value and the line differs from it; a value the records do not show is not a problem here (Aura\'s chain check holds the order until it is read). Each requested item must appear as a separate cart line at the requested quantity, nothing else may be in the cart, nothing shown out of stock, and the total of price times quantity over all lines must be within the budget. The newest record of a listing wins.\nWhen the pick rule is cheapest, most or least, also look at the other listings shown: if one of them clearly fits every requirement and beats the cart\'s choice on that rule, the cart is wrong.\nReturn ONE JSON object and nothing else: {"ok": true or false, "problems": ["short, concrete problem", ...], "better": [listing ids that should replace a cart line, best first]}. Use ok=false only for a problem the records clearly show or a requirement no record addresses.'
FITWORDS = 'Two kinds of listings of one store must work together: a device, and a part that is made for certain devices. Below are sample records of each kind. Find how these records say which device a part is for, and copy from them letter for letter: "device" = the few words that stand directly before a device\'s own model or series code in the device records; "part" = the few words that stand directly before the code of the device or devices a part is for in the part records. Copy only words that are in the records; give "" for a kind whose records do not state it. Return one JSON object: {"device": "...", "part": "..."}.'
FIT_SAMPLES = 5
FIT_SAMPLE_CHARS = 500
FIT_LEAD_CHARS = 40
CHECK_POINTS = 'How this type of store grades a listing whose attributes do not plainly decide a requirement was measured on its verdicts. Judge each point below by these rules; where they differ from the reading rules above, these come first. A point marked "no attribute named like the property": a wanted value that is a word, not a number, is met when it stands in the listing\'s title or under an attribute that speaks of that same property (not of a related one: another part, a port, a compatible device); a numeric limit is met only when an attribute that plainly names the same measure states a satisfying number, and a number in the title or a number written as a word does not meet it; a rule of not being some value is met only when the title or an attribute states another value of that property; a property the record mentions nowhere is not met; a requirement the category label itself states stays met by that category. A point marked "the attribute states": that attribute decides over the other attributes; the requirement is met when its value is the wanted value in other words (a synonym, an abbreviation or its long form, the same quantity in another unit), and also when it states a narrower kind or a near form of the wanted value while the listing\'s title or description states the wanted value itself; a clearly different, a more general or a blended value does not meet it, whatever the title says. A point that is not met is a problem; name in "better" a listing shown whose own attributes meet every requirement, if there is one.'
POINT_LIMIT = '\\b(?:at most|at least|under|over|below|above|less|more|between|within|up to)\\b'
POINT_NOT = '\\b(?:not|no|other than|unlike)\\b'
AUDIT_RECORDS = 30
AUDIT_CHARS = 90000
AUDIT_MORE = 150
AUDIT_NAME = 110
CHECK_FIT = "Fit between two items of the order is judged only from a requirement in force that states it (a model, a code, a series) and from AURA'S CODE CHECKS below: what a listing says it is meant for"
CHECK_FIT_UNREAD = "Fit between two items of the order is judged from a requirement in force that states it (a model, a code, a series) and from AURA'S CODE CHECKS below; where those checks say the code could not read a fit, judge that fit yourself from what the two records say they are or go with (a model reference, a series, a line naming what the part goes with or fits), and a part whose record names another model or series than the device's own is a problem. Apart from such a stated fit, what a listing says it is meant for"
CHECK_CHANGES = 'CHANGES IN FORCE (made by the shopper or the store after the REQUEST was written; REQUIREMENTS IN FORCE already hold them and supersede the REQUEST text: a requirement dropped here no longer applies even where the REQUEST still asks for it, and a changed value or budget replaces the one the REQUEST states):'
READING = 'the listing\'s attribute for a property decides when its key names that same property (any key spelling, one element of a list is enough, synonyms and unit conversions count, a value containing the required value\'s words counts, such as "deep teal" for teal, limits include the edge); a value under a key that adds the item\'s own name to the property (the product\'s "product shape") counts even when the bare key ("shape") says something else; a key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing; when no attribute names that property, the wanted value stated under another attribute or in the title or description counts (a bare figure that does not say what it measures counts for nothing); a requirement the category label itself states is met by that category; the category label must match the item; a rule of being unlike another listing\'s value counts as met unless the records show that same value; out-of-stock listings and listings that break the budget do not fit. ' + MEASURES
ROWS = 'A buying agent can open only a few of the listings below and wants to open first those likely to fit one requested item. The records are search result rows: a row is a summary, its page with the full attributes has not been read. Judge each row from its own text only, with these reading rules: ' + READING + '\nA row "breaks" when its text shows a value that breaks a requirement (another value of the same property, or another kind of product than the item). A row "meets" a requirement when its text shows a value that meets it. A requirement the row says nothing about is neither met nor broken; price, stock and the budget are not judged here. Leave out every row that neither breaks nor meets anything.\nReturn ONE JSON object and nothing else: {"breaks": [ids of the rows that break a requirement], "met": {"<id of a row that breaks nothing>": number of requirements its text shows met}}'
AUDIT = 'A buying agent wants to end without buying because it thinks nothing fits. Check the listing records shown against the requirements, with these reading rules: ' + READING + '\nEach requirement in REQUIREMENTS IN FORCE ends with where it comes from. One marked [from the shopper] or [read from another listing] is firm: judge every listing by it, even where the REQUEST does not mention it. One marked [from the request] was read from the REQUEST by another model and can be wrong in only two ways: it only restates another requirement of the same item in other words, or it is a fit or match that the REQUEST asks only of other items. Set such a requirement aside only when the REQUEST\'s own words show it, and list it under "set_aside"; judge by every other requirement. The budget, stock and the rules from the request are not requirements of an item: they always apply and are never set aside.\nRecords marked ROW were seen only as a search result row: their page (the attributes) has not been read, so they can be neither passed nor failed on a property the row does not show.\nReturn ONE JSON object and nothing else: {"fits": {"item number": [listing ids that appear to meet every requirement not set aside, cheapest first, at most 4]}, "set_aside": [{"item": item number, "requirement": "an item requirement set aside, as written"}], "open": [ids of ROW listings of a requested kind, inside the budget, whose page could show that they fit, most promising first, at most 6], "reason": "one sentence"}'
UNMIX = 'A shopper\'s request was read into firm requirements on a product. Some requirements take their value from another listing the request points at, and the words that pick out that other listing (its kind, its shop, the properties named after it with "with ...") are sometimes read by mistake as requirements on the product being bought. Using the request\'s wording, say which of the OTHER REQUIREMENTS below only describe that other listing. Return ONE JSON object and nothing else: {"describe_other": [those requirements copied exactly; empty when every one is a real requirement on the product]}'
TRAIL = 'A shopping agent is about to check out. Some requirements take their value from another listing instead of stating it, and a listing\'s page can send the reader on to a further listing for that property. The order counts only when the agent has opened in full every listing along each such chain. Follow each requirement\'s chain from the requirement\'s own description, link by link, through the pages\' own words, using the records below (OPENED: the agent has opened that page; ROW: its page not read, seen only as a search result row or by its attributes).\nReturn ONE JSON object and nothing else: {"chains": [{"need": the requirement copied exactly, "links": [{"id": the listing id when a record below is that link, else "", "about": how the requirement or the previous page describes that listing, "find": "for a link not found: search words (its shop and the values the description gives)"}], "done": true when the last link is an OPENED page that states the property\'s value itself (also when the requirement asks for a value other than or unlike that one: the page\'s value is what it is measured against), else false, "value": the property\'s value as stated on that last page; but when the requirement (or the REQUEST\'s own words for it) asks for a value that is well matched for, suits, goes together with or matches up with that value rather than literally the same value, and the page names what its value goes together with or pairs with (as "<its value> goes together with <other value>", or a rule listing such pairs), that other value; or ""}]}\nA record is a link only when it matches the whole description of that link: the shop or brand, the kind of product AND every property value the description gives (for example "a 10 pieces multipack" rules out the same shop\'s listing with 10 capsules and no multipack); when no record matches all of it, that link is not found yet, even if the same shop sells other listings of that kind. Give "find" for such a link: the shop\'s name and the description\'s values, as a few search words.\nList each chain\'s links in order and stop at the first link whose page is not OPENED or not found, since its words are still unknown.'
TRAIL_ROWS = '\n\nSEARCHES THE AGENT\'S CODE RAN FOR A LINK NOT SETTLED YET (your "find" words as you gave them; where they found no row: an amount spelled as the store spells it, the shop\'s own list, or your words with one left out; below each line, every row found whose page is not opened):\n'
TRAIL_REQUEST = "\n\nREQUEST (the shopper's own words: they tell whether a value is to be the same as the page's value or to go together with it):\n"
TRAIL_PAIRS = "\n\nSENTENCES OF THE OPENED PAGES ON EACH PROPERTY (copied by code from the pages' own text: read here what a page says its value goes together with):\n"
PAIR_SENTENCES = 3
PAIR_CHARS = 240
PAIR_PAGES = 8
TRAIL_PICK = '\nWhen one of these rows is the listing meant, give its id as that link\'s "id" and the agent opens its page. When the rows do not show enough to tell, add to that link "open": [the ids of the rows that may be it, the most likely first] and the agent opens those pages. A search that found no row is not run again: give other "find" words only when no listed row can be the listing.'
GATE = "A shopping agent is about to STAGE. The shopper's request asks for the steps below along the way. Decide from the numbered RECORD of what the agent has done whether each step due before this STAGE is done for the cart as it is now. A step counts as done only when a RECORD line shows it being done and, for a step about the cart or the order, that line comes after the cart last changed and its reply grants it; questions on a product's properties do not do a step.\nWhen a step is still missing, give the one store call that does it next: a tool from TOOLS with its arguments. A message to the shopper goes through the messaging tool: one short sentence or question about that step alone, in plain words, naming no product properties or values the step does not need. Give no call when every due step is done or when the messages or steps left cannot do the missing one. " + IRONY + '\nReturn ONE JSON object and nothing else: {"steps": [{"step": the step, "done": true or false, "lines": [the RECORD line numbers that show it done]}], "call": {"tool": "...", "args": {...}} or null, "hold": what a reply asks to change before going on, or "", "needs": [{"item": item number, "need": "property: constraint"} for each firm requirement such a reply states]}'
SWAP = "A listing in a shopping agent's cart has just sold out. Find replacements for that cart line among the other listing records shown, with these reading rules: " + READING + '\nReturn ONE JSON object and nothing else: {"fits": [{"id": listing id, "price": its price as a number as the record shows it} for every listing that appears to meet every requirement of the sold-out line\'s item, at most 6], "reason": "one sentence"}'
LIMIT = '(?:at most|at least|up to|under|over|below|above|within|(?:less|more|fewer) than|minimum|maximum)'
FIRM = '(?:at most|at least)'
DENIED = "(?:\\b(?:no|not|never|nothing)|n't)\\s*$"
NUMBER = '\\d+(?:,\\d{3})*(?:\\.\\d+)?(?:/\\d+)?(?:[ -]?[a-z]{1,8}(?![a-z]))?'
HEARD_NOT = '\\b(?:not|no|without|other than|unlike|never)\\b'
SENSE = 'A shopper answered a question from a shopping agent, and a reader wrote down what the answer asks of a listing. Hold each requirement the reader wrote against the answer itself. For each one, first write a value, as a listing would state it, that meets the requirement as written, and a value that breaks it; then say, going only by what the shopper\'s answer means, whether the shopper would accept a listing with each of the two values.\nGo by what the shopper wants to end up with, not by the turn of phrase. A sentence about what will be refused, skipped or sent back names the listings the shopper does not want: when those are the listings without a value, or the ones that fall short of it or fail to give it, that value is what the shopper wants; when they are the listings with a value, the shopper wants anything else. A limit keeps its own words ("at most N" takes N and anything below it, "at least N" takes N and anything above it) whatever the sentence around it says. ' + IRONY + '\nReturn ONE JSON object and nothing else: {"checks": [{"n": the requirement\'s number, "meets": "a value that meets it as written", "breaks": "a value that breaks it", "accepts_meets": true or false, "accepts_breaks": true or false}]}'
REHEAR = "Two readings of a shopper's answer disagree, and yours decides it. Below are the first reader's instructions, the questions and answers, and under SECOND LOOK what the two readings said. Read the answers again by those instructions, judge the doubt, and return the JSON object the instructions ask for and nothing else.\n\n"
FIRMNESS = 'One requirement a shopping agent took from a shopper\'s request cannot be tested in this store: no opened listing of that kind names such a property or states that value, and the searches for it showed no such listing. Read the request again and say what the request itself makes of it. It is firm when the request states it as something the product itself must have or be: a value, a limit, a kind, a size, or what it must fit or be made for when the request names that. It is not firm when it comes only from the story around the request (who will use it, where it will stand, what happened before, what it will be used alongside, when it should arrive), from a comparison or a figure of speech, or from words that only explain another requirement.\nReturn ONE JSON object and nothing else: {"quote": "the words of the request it was read from", "firm": true or false}'
DROPPED = 'A note to a shopping agent gives up something that was asked of a product, but no requirement in force is named after what it gives up. Say which stated words of the request the note means: a word of the product\'s name can itself state a property\'s value (in "cordless drill", "cordless" states the power source), and a wish is something the shopper would merely like.\nReturn ONE JSON object and nothing else: {"name_words": [the words of PRODUCT NAME, copied exactly, that state what the note gives up; [] when none does], "wishes": [the entries of WISHES, copied exactly, that the note gives up; [] when none]}'
SHAPE = 'A store tool returned the result below. Name its parts by the exact keys the result and the tool\'s parameters use. Return ONE JSON object and nothing else: {"rows": the key of the list of listings, "count": the key holding how many listings matched in all (not how many are shown), or null, "next": the key holding the value that asks for the following page, or null, "next_arg": the tool parameter that takes that value, or null, "price": the key, inside a row, of the listing\'s price, or null, "stock": the key, inside a row, that says whether the listing can be bought now, or null}'
GUARD_KEYS = 3
GUARD_SHARE = 0.0
GUARD_GAP = 0.34
NOT_PROPERTY = '\\b(?:options?|variants?|models?|sku|ids?|codes?|asin|upc|ean|barcodes?|warrant\\w*|video|url|links?|images?|photos?|condition)\\b'
CATCH_ALL = '^(?!.*\\b(?:types?|styles?|kinds?|shapes?)\\b).*\\b(?:features?|functions?|highlights?|specifications?|descriptions?|includ\\w*|accessor\\w*|extras?|misc\\w*)\\b'
FIT_CODE = '[A-Z][A-Za-z]{0,5}[ -]?(?:\\d{3,6}|\\d{1,5}[xX]{1,3})'
PART_CODE = '[A-Z]{1,5}\\d{0,3}-?\\d{3,7}'
LINK_ROWS = 3
LINK_FAMILIES = 12
LOOP_EFFORT = 'low'
AUDIT_PART = '\nThis check is about {names} only: every other requested item already has a line in the cart (IN THE CART gives each line with its price, which counts toward a budget in total, and its record, to judge a fit or a condition against), so only the requirements and the listing records of what is under check are shown, and "fits" names listings for it alone.'
AUDIT_EFFORT = 'low'
BRIEF_EFFORT = 'low'
PLAN_EFFORT = 'low'
AUDIT_DEAR_EFFORT = 'low'
CHECK_EFFORT = 'low'
ROWS_EFFORT = 'low'
TRAIL_EFFORT = 'low'
AUDIT_TOKENS = 8000
TELL_STEP = '\\b(?:tell|tells|inform|state|report|show|announce|share|notify|give|read out|let (?:the shopper|them|him|her|me) know)\\b'
TOTAL_STEP = '\\b(?:total|sum|amount|cost|bill)\\b'
SEND_STEP = '\\bsends?\\b'
MAKER_ARG = 'make|maker|brand|marque|vendor|seller|shop|merchant|manufactur'
ASK_STEP = '\\b(?:ask\\w*|check with|consult|agree\\w*|permission|consent|answer|repl\\w+|choose|choice|pick between|wait for)\\b'
JOINERS = 'and|the|with|for|but|nor|yet|only|also|that|this|these|those|from|into|onto|than|then|its|are|was|has|have|had|any|all|each|both|either|neither|which|what|when|where|whose|such|per|via'
FALLBACK_MEASURE = '\\b(?:requirements?|musts?|needs?|criteria|criterion|conditions?|rules?|constraints?)\\b'
CONDITION = '\\b(?:unless|if|when|whenever|provided|otherwise)\\b'
POINTING = '\\b(?:pages?|listings?|carr(?:y|ies)|sells?|sold|shops?|store|points|pointed|named|names)\\b'
NEGATED = '\\b(?:not|never|unlike|other than|different|except|anything but)\\b'
SAME_VALUE_MIN = 3
GLUE_MAX = 3
GLUED_FORMS = 1
EARLY_SHOWN = 6
CODE_FRAME = '^(?:fits?|fitting|every|models?|series)$'
NOTE_MIN = 20
NOTE_STOP = 'the a an of for and with from this that not to in on is are its it by or as at be has have'
NOTE_POINTING = 'refer check use go look take taken see product listing item page instead rather than different other another one which whose made sold come comes'
NOTE_ELSE = 'elsewhere'
NOTE_COUNTS = 'two three four both lowest highest'
NOTE_MARGIN = 0.5
NOTE_COVER = 0.6
HEAD_WORDS = 6
LINK_CUT = '\\(or the listing|\\bor the listing|\\band chase|\\bchase up|following every|however much|either outright|, no other|\\brather than|\\binstead of|\\bnot (?:to|by|from) this|, not |\\. |\\bbecause\\b|\\bas that property'
MAKER_KEY = '(?i)vendor|maker|\\bmake\\b|^make|brand|manufactur'
SELLER_KEY = '(?i)seller|merchant|trader|shop|store'
SURE_CUT = '(?i)\\(or the listing|\\bor the listing|\\band chase|\\bchase up|following every|however much|either outright|, no other|\\band follow'
LINK_PICK = 'A shopping agent must find the listing that a requirement points at. It has searched the shop named in the description and read the listings below (each with its title, category, facts and the seller\'s note).\nWhich listing is the one described? It is the one only when it matches the whole description: the shop, the kind of product and every value the description gives. A seller\'s note that says the listing is not of a described value, or that such a version exists elsewhere, rules it out. When none of them matches, give an empty id.\nReturn ONE JSON object and nothing else: {"id": "the listing id or empty", "why": "one short sentence"}'
FOLLOW_WORDS = 5
VALUE_FILL = frozenset((NOTE_STOP + ' ' + NOTE_POINTING + ' these any ones each items products listings pages seller sells shop store look taken value values listed lists list say says gives give chase up following every turn names name points point forwards forward exactly specifies whatever described description').split())

def _codes(text: Any) -> list[str]:

    if 0:

        pass
    found = re.findall('\\b' + FIT_CODE + '\\b', str(text or ''))
    return [re.sub('[\\s-]+', ' ', c).strip().lower() for c in found if not re.fullmatch('[A-Z][a-z]+ (?:19|20)\\d\\d', c)]

def _code_hit(pattern: str, code: str) -> bool:

    if 0:

        pass
    wide, plain = (re.sub('[\\s-]+', '', pattern), re.sub('[\\s-]+', '', code))
    stem = wide.rstrip('x')
    if stem != wide and stem[-1:].isdigit():
        return plain.startswith(stem) and len(plain) == len(wide)
    return wide == plain

def _lead_pattern(lead: str) -> str:

    if 0:

        pass
    return '\\s+'.join((re.escape(word) for word in lead.split()))

def _sxfit_marks(text: Any, leads: tuple[tuple[str, ...], tuple[str, ...]]=((), ())) -> dict[str, Any]:
    text = str(text or '')
    own = re.search('[\\[(]\\s*(?:part\\s+)?(' + PART_CODE + ')\\s*[\\])]', text, re.I)
    codes: list[str] = []
    for hit in re.finditer('\\bmodel\\s*(?:no\\.?|number|#)?\\s*[:.]?\\s*(?!(?:no|number)\\b)(' + FIT_CODE + ')\\b', text, re.I):
        codes += _codes(hit.group(1))
    for hit in re.finditer('\\b(?:also sold as|also known as|sold also as|sold in [^.;]{1,40}? as)\\s+([^.;]+)', text, re.I):
        codes += _codes(hit.group(1))
    works: list[str] = []
    bars: list[str] = []
    for hit in re.finditer('\\b(?<!not )(?<!never )(?:works with|compatible with|fits)\\s*:?\\s+([^.;]+)', text, re.I):
        if not re.search('\\bpart\\s+' + PART_CODE + '\\s+also\\s+$', text[max(0, hit.start() - 40):hit.start()], re.I):
            cut = re.split('(?i)\\b(?:except|excluding|but not)\\b', hit.group(1), maxsplit=1)
            works += _codes(cut[0])
            bars += _codes(cut[1]) if len(cut) > 1 else []
    for lead in leads[0]:
        for hit in re.finditer(_lead_pattern(lead) + '\\s*[:.]?\\s*(' + FIT_CODE + ')\\b', text, re.I):
            codes += [c for c in _codes(hit.group(1)) if c not in codes]
    for lead in leads[1]:
        for hit in re.finditer(_lead_pattern(lead) + '\\s*:?\\s+([^.;]+)', text, re.I):
            works += [c for c in _codes(hit.group(1)) if c not in works]
    return _sxmarks_record(text, own, codes, works, bars)

def _sxmarks_record(text, own, codes, works, bars):
    also = [(hit.group(1).upper(), _codes(hit.group(2))) for hit in re.finditer('\\bpart\\s+(' + PART_CODE + ')\\s+also fits\\s*:?\\s*([^.;]+)', text, re.I)]
    more = re.search('\\b(?:more|details|see|read)\\s+(?:on|at|under|about)?\\s*(?:the\\s+)?part\\s+(' + PART_CODE + ')', text, re.I)
    fam, named = _series_marks(text)
    return {'own': own.group(1).upper() if own else '', 'codes': codes, 'works': works, 'bars': bars, 'also': also, 'more': more.group(1).upper() if more else '', 'fam': fam, 'named': named}

def _series_marks(text: str) -> tuple[list[str], list[str]]:

    if 0:

        pass
    fam = {hit.upper() for hit in re.findall('\\b([A-Za-z]{1,5}\\d{1,3})-\\d{2,7}\\b', text)}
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
_ID_NAMED: dict[str, bool] = {}

def _id_named(name: str) -> bool:
    if type(name) is not str:
        return bool(re.search(ID_FIELD, name, re.I))
    sx_known = _ID_NAMED.get(name)
    if sx_known is None:
        sx_known = bool(re.search(ID_FIELD, name, re.I))
        if len(name) <= _WORDS_KEY:
            if len(_ID_NAMED) >= _WORDS_CAP:
                _ID_NAMED.clear()
            _ID_NAMED[name] = sx_known
    return sx_known
FAIL_KEY = 'error|fail|(?<!de)fault|trouble(?!shoot)|denied|refus|invalid'

def _failed(observation: Any) -> bool:

    if 0:

        pass
    if not isinstance(observation, dict) or not 0 < len(observation) <= 3:
        return False
    if any((value and re.search(FAIL_KEY, str(key), re.I) for key, value in observation.items())):
        return True
    only = next(iter(observation.values()))
    return len(observation) == 1 and isinstance(only, str) and (0 < len(only) <= 40) and (' ' not in only)

def _cart_refused(observation: Any) -> bool:

    if 0:

        pass
    if not isinstance(observation, dict) or not 0 < len(observation) <= 3:
        return False
    if not all((v is None or v is False or isinstance(v, str) or (isinstance(v, (int, float)) and (not isinstance(v, bool))) for v in observation.values())):
        return False
    return any((value and re.search(FAIL_KEY, str(key), re.I) for key, value in observation.items()))

def _sxplain(text: str) -> Any:
    bare = text.strip()
    low = bare.lower()
    if low in ('true', 'false'):
        return low == 'true'
    if low in ('none', 'null', ''):
        return None
    money = re.fullmatch('[$€£]?\\s?((?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?)', bare)
    if money and (not re.match('0\\d', money.group(1))):
        number = float(money.group(1).replace(',', ''))
        return int(number) if number.is_integer() and '.' not in money.group(1) else number
    return bare

def _block_value(text: str) -> Any:
    found = _sxplain(text)
    return text.strip() if isinstance(found, bool) or (found is None and text.strip()) else found

def _sxpair(text: str, mark: str) -> tuple[str, str] | None:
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
    if parts and (not _sxpair(parts[0].strip(), mark)):
        return ([], 0)
    named = _sxfields_of_parts(parts, between, heading, fields, named, mark)
    return (fields, named) if len(parts) else ([], 0)

def _sxfields_of_parts(parts, between, heading, fields, named, mark):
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
        pair = _sxpair(bare, mark)
        if pair:
            fields.append(pair)
            named += 1
        elif fields:
            name, value = fields[-1]
            fields[-1] = (name, value + between + bare)
    return named

def _sxattr_block(text: str) -> dict[str, Any] | None:
    bare = text.strip()
    if len(bare) < 5:
        return None
    if bare[0] in '{[' and bare[-1] in '}]':
        try:
            parsed = json.loads(bare)
            return parsed if isinstance(parsed, dict) else None
        except (ValueError, RecursionError):
            found = dict(re.findall('[\'"]?([A-Za-z][\\w ./-]{0,38})[\'"]?\\s*[:=]\\s*[\'"]?([^,\'"}\\]]*)', bare))
            return {k.strip(): _sxplain(v) for k, v in found.items()} if len(found) >= 2 else None
    if '=' in bare:
        out: dict[str, Any] = {}
        last = ''
        parts = [p for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', bare) if p.strip()]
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
    return _sxlisted_pairs(bare)

def _sxlisted_pairs(bare):
    lines = [line for line in bare.splitlines() if line.strip()]
    if len(lines) >= 2 and all((re.match(LIST_BULLET, line) for line in lines)):
        pairs = [_sxpair(line.strip(), ': ') for line in lines]
        if all(pairs):
            return {name: _sxplain(value) for name, value in pairs}
    for between in (', ', '; '):
        if between in bare and ': ' in bare:
            pairs = [_sxpair(part.strip(), ': ') for part in bare.split(between)]
            if len(pairs) >= 2 and all(pairs) and all(('.' not in name and len(value) <= BLOCK_VALUE for name, value in pairs)):
                return {name: _sxplain(value) for name, value in pairs}
    return None

def _record_text(text: str) -> dict[str, Any] | None:
    best = _sxwidest_split(text)
    if best is None:
        return None
    sx_record: dict[str, Any] = {}
    for name, value in best[1]:
        if name in sx_record:
            continue
        inner = _sxattr_block(value)
        sx_record[name] = inner if inner else value.strip() if _id_named(name) else _sxplain(value)
    return sx_record

def _sxwidest_split(text):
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
    return best

def _table_text(text: str) -> list[dict[str, Any]] | None:
    lines = [line.strip().strip('|').strip() for line in text.splitlines() if line.strip() and (not re.fullmatch('[\\s|:+=-]+', line))]
    if len(lines) < 2:
        return None
    return _sxtable_of_lines(lines)

def _sxtable_of_lines(lines):
    for between in ('|', '\t', ';', ','):
        cells = [[c.strip() for c in line.split(between)] for line in lines]
        size = len(cells[0])
        if size < 3 or any((len(row) != size for row in cells)) or (not all((re.fullmatch(FIELD_NAME, c) for c in cells[0]))):
            continue
        if any((re.fullmatch('[\\d.,$]+', c) for c in cells[0])):
            continue
        return [{name: _sxplain(c) for name, c in zip(cells[0], row)} for row in cells[1:]]
    return None

def _records_text(text: str) -> Any:
    bare = text.strip()
    if len(bare) < 12:
        return None
    if bare[0] in '{[':
        try:
            return _sxrestore(json.loads(bare))
        except (ValueError, RecursionError):
            pass
    for parts in (re.split('\\n\\s*\\n', bare), bare.splitlines()):
        if len(parts) >= 2:
            rows = [_record_text(p) for p in parts]
            good = [r for r in rows if r]
            if len(good) >= 2 and len(good) * 5 >= len(parts) * 4 and (len({next(iter(r)) for r in good}) == 1):
                return good
    return _sxsingle_record(bare)

def _sxsingle_record(bare):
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
    if len(text) < 5 or '=' not in text or (not re.search('; | \\| |\\n', text)):
        return text
    parts = [p for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', text.strip()) if p.strip()]
    if len(parts) < 2 or not all((re.fullmatch('[^=:]{1,40}=[^=]{0,200}', p.strip()) for p in parts)):
        return text
    return _sxattr_block(text) or text

def _sxpairs_block(rows: list[Any], in_record: bool) -> dict[str, Any] | None:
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
    return _sxrows_as_pairs(first, rows, out, in_record)

def _sxrows_as_pairs(first, rows, out, in_record):
    if isinstance(first, (list, tuple)):
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 2 or (not isinstance(row[0], str)) or isinstance(row[1], (dict, list)) or (not 0 < len(row[0]) <= BLOCK_NAME):
                return None
            out[row[0].strip()] = row[1]
        return out
    if in_record and all((isinstance(r, str) for r in rows)):
        for row in rows:
            pair = _sxpair(row.strip(), ': ') or _sxpair(row.strip(), '=')
            if not pair or len(pair[1]) > BLOCK_VALUE or len(pair[0].split()) > 3:
                return None
            out[pair[0]] = _sxplain(pair[1])
        return out
    return None

def _column_rows(node: dict[str, Any]) -> dict[str, Any]:

    if 0:

        pass
    heads = [k for k, v in node.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(c, str) and re.fullmatch(FIELD_NAME, c) for c in v))]
    return _rows_named(heads, node)

def _rows_named(heads, node):

    if 0:

        pass
    for head in heads:
        names = node[head]
        for key, rows in node.items():
            if key != head and isinstance(rows, list) and rows and all((isinstance(r, (list, tuple)) and len(r) == len(names) for r in rows)):
                out = {k: v for k, v in node.items() if k != head}
                out[key] = [dict(zip(names, row)) for row in rows]
                return out
    return node

def _id_texts(sx_record: dict[str, Any]) -> dict[str, Any]:
    if not any((isinstance(v, str) and ' ' in v for v in sx_record.values())):
        return sx_record
    return {k: str(v) if isinstance(v, int) and (not isinstance(v, bool)) and _id_named(k) and (abs(v) >= 100) else v for k, v in sx_record.items()}

def _keyed_rows(node: dict[str, Any]) -> list[dict[str, Any]] | None:

    if 0:

        pass
    rows = list(node.values())
    if len(rows) < 2 or not all((isinstance(r, dict) and len(r) >= RECORD_FIELDS for r in rows)) or (not all((re.search('\\d', str(k)) and ' ' not in str(k) for k in node))):
        return None
    return _rows_with_ids(rows, node)

def _rows_with_ids(rows, node):

    if 0:

        pass
    if len(set(rows[0]).intersection(*rows[1:])) < RECORD_FIELDS:
        return None
    return [r if any((_id_named(str(x)) for x in r)) else {'id': str(k), **r} for k, r in node.items()]

def _holds_id(node: dict[str, Any]) -> bool:

    if 0:

        pass
    return any((_id_named(str(k)) for k in node))

def _sxflat_block(node: dict[str, Any]) -> dict[str, Any]:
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
    found = _sxrestore(value, depth + 1, carded, page)
    if isinstance(value, str) and isinstance(found, dict) and (len(found) < NOTE_FIELDS) and (not _holds_id(found)) and (not any((_id_like(v) for v in found.values()))):
        return value
    return found

def _sxrestore(value: Any, depth: int=0, in_record: bool=False, page: bool=True) -> Any:
    if depth > 7:
        return value
    if isinstance(value, str):
        found = _records_text(value)
        return found if found is not None else value
    if isinstance(value, list):
        block = _sxpairs_block(value, in_record and page)
        if block:
            return block
        return [_restore_field(v, depth, False, page) for v in value]
    if isinstance(value, dict):
        node, out = _sxrestored_node(value, depth, page)
        out = _flat_blocks(depth, node, out)
        if len(out) == 1:
            only = next(iter(out.values()))
            if isinstance(only, dict) and len(only) >= RECORD_FIELDS and isinstance(next(iter(value.values())), str):
                return only
        return out
    return value

def _sxrestored_node(value, depth, page):
    node = _id_texts(_column_rows(value))
    carded = len(node) >= RECORD_FIELDS or _holds_id(node)
    keyed = {k: _keyed_rows(v) if isinstance(v, dict) else None for k, v in node.items()}
    node = {k: keyed[k] or v for k, v in node.items()}
    listing = _holds_id(node) or any((_id_like(v) for v in node.values()))
    out = {k: _restore_field(v, depth, carded, page) if not isinstance(v, str) or len(node) <= 2 else _block_text(v) if listing else v for k, v in node.items()}
    return (node, out)

def _flat_blocks(depth, node, out):
    if depth <= 3:
        out = {k: _sxflat_block(v) if isinstance(v, dict) and any((isinstance(x, dict) for x in v.values())) and (not any((isinstance(x, list) for x in v.values()))) and isinstance(next(iter(v.values()), None), (dict, str, int, float)) and (len(node) >= RECORD_FIELDS) and (not _holds_id(v)) else v for k, v in out.items()}
    return out
_FIRST_SPELLING: dict[str, str] = {}

def _sxjoin_twins(held: str, value: str) -> str:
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

    if 0:

        pass
    return re.sub('(\\d)\\s+([a-z]{1,3})(?![a-z0-9])', '\\1\\2', text.lower())

def _id_rising(ids: list[str]) -> bool:

    if 0:

        pass
    tails = [re.search('([0-9a-f]{6,})$', str(i or '')) for i in ids]
    if len(ids) < 3 or None in tails:
        return False
    spots = [int(t.group(1), 16) / 16 ** len(t.group(1)) for t in tails if t]
    return all((a < b for a, b in zip(spots, spots[1:])))

def _text_words(text: str) -> set[str]:

    if 0:

        pass
    low = text.lower()
    return set(re.findall('[a-z0-9]+', low)) | set(re.findall('[a-z0-9]+', _glued(low)))

def _value_tokens(value: str) -> list[str]:

    if 0:

        pass
    low = _glued(value)
    return re.findall('[a-z0-9]{3,}', low) or re.findall('[0-9]+[a-z]|[0-9]*[a-z][a-z0-9]+', low) or re.findall('[0-9]+', low)

def _sxdistinct_values(pairs: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    words = [set(value.lower().split()) for value, _ in pairs]
    out: list[tuple[str, bool]] = []
    for at, (value, told) in enumerate(pairs):
        if not words[at]:
            continue
        wider = _wider_values(words, at)
        if wider:
            continue
        told = told or any((pairs[j][1] for j, other in enumerate(words) if j != at and other <= words[at]))
        out.append((value, told))
    return out

def _wider_values(words, at):

    if 0:

        pass
    wider = [j for j, other in enumerate(words) if j != at and words[at] <= other and (words[at] != other or j < at)]
    return wider

def _fold_twins(node: Any, depth: int=0) -> Any:
    if depth > 5:
        return node
    if isinstance(node, list):
        return [_fold_twins(v, depth + 1) for v in node]
    if not isinstance(node, dict):
        return node
    out = _sxfolded_keys(node, depth)
    return out if len(out) >= 2 or len(node) < 2 else {k: _fold_twins(v, depth + 1) for k, v in node.items()}

def _sxfolded_keys(node, depth):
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
        elif isinstance(out[first], str) and isinstance(value, str) and (not _id_named(name)):
            out[first] = _sxjoin_twins(out[first], value)
        else:
            out[key] = _fold_twins(value, depth + 1)
    return out

def _dump(value: Any) -> str:

    if 0:

        pass
    try:
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    except (TypeError, ValueError):
        return str(value)

def _clip(value: Any, limit: int, depth: int=0) -> Any:

    if 0:

        pass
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

    if 0:

        pass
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
    return _braced_obj(text)

def _braced_obj(text):

    if 0:

        pass
    left, right = (text.find('{'), text.rfind('}'))
    if 0 <= left < right:
        try:
            got = json.loads(text[left:right + 1])
            return got if isinstance(got, dict) else None
        except ValueError:
            return None
    return None

def _reply_obj(text: Any) -> dict[str, Any] | None:

    if 0:

        pass
    got = _json_obj(text)
    if got is not None or not isinstance(text, str):
        return got
    found = None
    at = text.find('{')
    while at >= 0:
        try:
            got, end = json.JSONDecoder().raw_decode(text, at)
        except ValueError:
            at = text.find('{', at + 1)
            continue
        if isinstance(got, dict):
            found = got
        at = text.find('{', end)
    return found
_WORDS: dict[str, str] = {}
_WORDS_KEY = 200
_WORDS_CAP = 50000

def _words(key: str) -> str:
    text = str(key)
    sx_known = _WORDS.get(text)
    if sx_known is not None:
        return sx_known
    split = re.sub('([a-z0-9])([A-Z])', '\\1 \\2', text)
    words = re.sub('[\\s_.\\-]+', ' ', split).strip().lower()
    if len(text) <= _WORDS_KEY:
        if len(_WORDS) >= _WORDS_CAP:
            _WORDS.clear()
        _WORDS[text] = words
    return words

def _snake(key: str) -> str:

    if 0:

        pass
    return _words(key).replace(' ', '_')

def _singular(w: str) -> str:

    if 0:

        pass
    return w[:-1] if len(w) > 3 and w.endswith('s') else w

def _sxone_edit(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum((x != y for x, y in zip(a, b))) == 1
    short, long = (a, b) if len(a) < len(b) else (b, a)
    return any((long[:k] + long[k + 1:] == short for k in range(len(long))))

def _same_property(a: str, b: str) -> bool:
    x, y = (_words(a).split(), _words(b).split())
    return bool(x) and len(x) == len(y) and all((p == q or (min(len(p), len(q)) >= 5 and p[:3] == q[:3] and _sxone_edit(p, q)) for p, q in zip(x, y)))

def _stem(text: str) -> frozenset[str]:

    if 0:

        pass
    return frozenset((_singular(w) for w in _words(text).split()))

def _roots(text: str) -> set[str]:

    if 0:

        pass
    out = set()
    for w in _words(text).split():
        w = w[:-2] if re.search('(?:ch|sh|ss|x|z)es$', w) else w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w
        if len(w) >= 3 and w not in ('and', 'for', 'the', 'with'):
            out.add(w)
    return out
NEAR_SMALL = frozenset({'the', 'a', 'an'})
NEAR_HEAD = '^(?:only|exactly|just|nothing short of|nothing less than|matching)\\s+'
NEAR_TAIL = '\\s+(?:only|and nothing else|or (?:higher|more|above|greater|bigger|larger|longer|thinner|under|less|lower|below|smaller|fewer|shorter))$'
NEAR_CONDITION = '\\b(?:unless|except|only if|if the|if it|if its|when the|in case)\\b'
NEAR_LINKED = '\\b(?:same as|unlike|good fit|fit for|fits|suits?|goes? with|go together|matches up|match(?:es|ing)? the|listed|chosen|picked)\\b'
NEAR_NEGATED = '^(?:not|no|never|anything but|anything except|other than)\\b'
NEAR_YES_NO = ('yes', 'true', 'no', 'false')

def _near_words(text: str, camel: bool=True) -> list[str]:

    if 0:

        pass
    text = (_words(str(text)) if camel else str(text).lower()).replace('&', ' and ')
    return [_singular(w) for w in re.sub('[^a-z0-9.]+', ' ', text).split() if w.strip('.') and w not in NEAR_SMALL]

def _near_holds(want: str, have: str) -> bool:

    if 0:

        pass
    forms = (_near_words(have), _near_words(have, False))
    h = set(forms[0]) | set(forms[1])
    return _words_held(want, h, forms)

def _words_held(want, h, forms):

    if 0:

        pass
    for w in (_near_words(want), _near_words(want, False)):
        if not w:
            continue
        if all((x in h or (len(x) >= 4 and any((y.startswith(x) for y in h))) for x in w)):
            return True
        if len(w) >= 2 and any((''.join(w) in ''.join(f) for f in forms)):
            return True
    return False

def _sxnear_within(limit: str, value: str) -> bool | None:
    mine = _sxlimits(limit)
    if len(mine) != 1:
        return None
    word, _, (bound, unit), _, _ = mine[0]
    seen = [x for x, u in _sxamounts(value) if u == unit or not u or (not unit)]
    if not seen:
        return None
    low = word in ('at least', 'over', 'above', 'minimum', 'more than')
    return any((x >= bound - 1e-09 if low else x <= bound + 1e-09 for x in seen))

def _spelled(text: str) -> frozenset[str]:

    if 0:

        pass
    return frozenset((re.sub('our$', 'or', w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w) for w in _words(text).split()))

def _title_states(title: str, value: str) -> bool:

    if 0:

        pass
    text = value.strip().lower()
    if not re.search('[a-z]', text):
        return False
    pattern = '[\\s_-]*'.join((re.escape(part) for part in re.split('[\\s_-]+', text) if part))
    return bool(re.search('(?<![a-z0-9])' + pattern + 's?(?![a-z0-9])', title.lower()))

def _sxand_compound(held: str, value: str) -> bool:
    text = _words(held)
    if re.search('[,/;|]', text):
        return False
    parts = [p.strip() for p in re.split('\\s+(?:and|&)\\s+', text) if p.strip()]
    want = _words(value)
    if len(parts) != 2 or any((len(p.split()) > 2 for p in parts)):
        return False
    same = [_spelled(p) == _spelled(want) for p in parts]
    return any(same) and (not all(same))

def _rule_key(subject: frozenset[str], key: frozenset[str]) -> bool:

    if 0:

        pass
    return bool(key) and (key <= subject or _names(subject, key))

def _names(prop: frozenset[str], key: frozenset[str]) -> bool:

    if 0:

        pass
    if not prop or not key:
        return False
    return prop == key or prop <= key or (len(key) >= 2 and key <= prop)

def _free_texts(props: dict[str, Any]) -> list[str]:

    if 0:

        pass
    return [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and ('enum' not in v)]

def _kinds(schema: dict[str, Any]) -> list[str]:

    if 0:

        pass
    kind = schema.get('type')
    if isinstance(kind, str):
        return [kind]
    return [k for k in kind or [] if isinstance(k, str)]

def _fits_kind(value: Any, kind: str) -> bool:

    if 0:

        pass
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

def _cut_words(text: str, limit: int) -> str:

    if 0:

        pass
    if len(text) <= limit:
        return text
    head = text[:limit]
    if text[limit].isspace():
        return head.rstrip()
    space = head.rstrip().rfind(' ')
    return head[:space].rstrip() if space > 0 else head

def _value_forms(value: str, floor: bool=False) -> list[str]:

    if 0:

        pass
    low = ' '.join(value.lower().split())
    match = re.fullmatch('(\\d+) ?([a-z]+|")', low)
    if not match:
        return []
    number, unit = match.groups()
    forms = [number + unit] if ' ' in low and unit.isalpha() and (len(unit) <= GLUE_MAX) and (unit != 'in') else []
    return forms + ([number] if floor and len(number) >= 2 else [])

def _sxglued_forms(value: str, texts: list[str]) -> list[str]:
    match = re.fullmatch('(\\d) ?([a-z]{2,})', ' '.join(value.lower().split()))
    if not match:
        return []
    number, unit = match.groups()
    stem = unit[:-1] if unit.endswith('s') and len(unit) > 3 else unit
    tally: dict[str, int] = {}
    for text in texts:
        low = text.lower()
        counts = set(re.findall('(?<![a-z0-9.])(\\d+)[ -]?' + re.escape(stem) + 's?(?![a-z])', low))
        if not counts:
            continue
        forms = _page_notations(low, counts, unit, number)
        for form in forms:
            tally[form] = tally.get(form, 0) + 1
    return sorted(tally, key=lambda f: (-tally[f], f))[:GLUED_FORMS]

def _page_notations(low, counts, unit, number):

    if 0:

        pass
    forms = set()
    for hit in re.finditer('(?<![a-z0-9.])(?:(\\d+)([a-z]{1,2})|([a-z]{1,2})(\\d+))(?![a-z0-9]|\\.\\d)', low):
        count, letters = (hit.group(1), hit.group(2)) if hit.group(1) else (hit.group(4), hit.group(3))
        if count in counts and (not unit.startswith(letters)):
            forms.add(number + letters if hit.group(1) else letters + number)
    return forms

def _note_words(text: Any) -> set[str]:

    if 0:

        pass
    out = set()
    stop = NOTE_STOP.split()
    for word in re.findall('[a-z0-9]+', str(text or '').lower()):
        if word in stop:
            continue
        word = _add_stem(word, out)
    return out

def _add_stem(word, out):

    if 0:

        pass
    if len(word) > 7 and word.endswith('ness'):
        word = word[:-4]
    elif len(word) > 3 and word.endswith('s') and (not word.endswith('ss')):
        word = word[:-1]
    out.add(word[:-1] if len(word) > 4 and word.endswith('e') else word)
    return word

def _sxamounts(text: Any) -> list[tuple[float, str]]:
    low = re.sub('(?<=\\d),(?=\\d{3}(?!\\d))', '', str(text or '').lower())
    out: list[tuple[float, str]] = []
    for hit in re.finditer('(?<![a-z0-9.])(\\d+(?:\\.\\d+)?)(?:/(\\d+))?(?:[ -]?([a-z]{1,8})(?![a-z]))?', low):
        value = float(hit.group(1))
        if hit.group(2) and float(hit.group(2)):
            value /= float(hit.group(2))
        out.append((value, next(iter(_note_words(hit.group(3) or '')), '')))
    return out

def _amount_texts(text: Any) -> list[tuple[str, tuple[float, str]]]:
    out: list[tuple[str, tuple[float, str]]] = []
    for hit in re.finditer('(?<![a-z0-9.])\\d+(?:\\.\\d+)?(?:/\\d+)?[ -]?[a-z]{1,8}(?![a-z])', str(text or '').lower()):
        got = _sxamounts(hit.group(0))
        if len(got) == 1 and got[0][1]:
            out.append((hit.group(0), got[0]))
    return out

def _prefix_apart(unit: str, other: str) -> bool:

    if 0:

        pass
    if not unit or not other or unit == other or (max(len(unit), len(other)) > 3):
        return False
    return unit[1:] == other or other[1:] == unit or (len(unit) == len(other) and unit[1:] == other[1:])

def _sxsame_amount(one: tuple[float, str], other: tuple[float, str]) -> bool:
    (a, unit), (b, other_unit) = (one, other)
    if _prefix_apart(unit, other_unit):
        low, high = sorted((abs(a), abs(b)))
        return low > 0 and any((abs(high / low - 1000.0 ** n) <= 0.025 * 1000.0 ** n for n in (1, 2, 3, 4)))
    return abs(a - b) <= 1e-09 * max(1.0, abs(a), abs(b))

def _sxlimits(text: Any, bare: bool=False, words: str=LIMIT) -> list[tuple[str, str, tuple[float, str], int, int]]:
    text = str(text or '')
    out = []
    for hit in re.finditer('(?<![a-z0-9.])(?:(' + words + ')\\s+)' + ('?' if bare else '') + '(' + NUMBER + ')', text, re.I):
        amounts = _sxamounts(hit.group(2))
        if amounts:
            out.append((' '.join((hit.group(1) or '').lower().split()), ' '.join(hit.group(0).split()), amounts[0], hit.start(), hit.end()))
    return out

def _sxreply_limit(need: str, replies: list[str]) -> str:
    prop, colon, value = need.partition(':')
    mine = _sxlimits(value, True)
    if not colon or len(mine) != 1 or len(_sxamounts(value)) != 1:
        return ''
    word, _, amount, start, end = mine[0]
    said = _limits_said(replies, amount)
    if len({theirs for theirs, _, _ in said}) != 1 or any((denied for _, _, denied in said)) or said[0][0] == word:
        return ''
    return f'{prop}:{value[:start]}{said[0][1]}{value[end:]}'

def _limits_said(replies, amount):
    said = [(theirs, phrase, bool(re.search(DENIED, reply[:at], re.I))) for reply in replies for theirs, phrase, other, at, _ in _sxlimits(reply, False, FIRM) if other == amount]
    return said

def _sentences(text: Any) -> list[str]:

    if 0:

        pass
    return [s.strip() for s in re.split('(?<=[.!?])\\s+(?=[A-Z])|;\\s+', str(text or '')) if s.strip()]

def _mentions(text: Any, name: str) -> bool:

    if 0:

        pass
    return bool(name) and bool(re.search('(?<![a-z0-9])' + re.escape(name.lower()) + '(?![a-z0-9])', str(text or '').lower()))

def _item_number(value: Any) -> int | None:

    if 0:

        pass
    number = _count(value)
    if number is None and isinstance(value, str):
        found = re.fullmatch('\\s*(?:item\\s*)?#?\\s*(\\d+)\\s*', value, re.I)
        number = int(found.group(1)) if found else None
    return number
SOURCES = ('from the request', 'from the shopper', 'read from another listing')

def _bare_need(value: Any) -> str:

    if 0:

        pass
    text = str(value or '')
    for source in SOURCES:
        text = re.sub(re.escape(f'[{source}]'), ' ', text, flags=re.I)
    text = re.sub('\\(the page it points at gives:[^)]*\\)', ' ', text, flags=re.I)
    return ' '.join(re.findall('[a-z0-9]+', text.lower()))

def _shape(value: Any, schema: Any, where: str, faults: list[str]) -> Any:
    if not isinstance(schema, dict):
        return value
    kinds = _kinds(schema)
    if kinds and (not any((_fits_kind(value, k) for k in kinds))):
        value = _sxcoerced(kinds, value)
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
        value = _cut_words(value, schema['maxLength'])
    if isinstance(value, str) and isinstance(schema.get('minLength'), int) and (len(value) < schema['minLength']):
        faults.append(f'{where} is too short')
    if isinstance(value, (int, float)) and (not isinstance(value, bool)):
        if isinstance(schema.get('minimum'), (int, float)) and value < schema['minimum']:
            faults.append(f"{where} is below {schema['minimum']}")
        if isinstance(schema.get('maximum'), (int, float)) and value > schema['maximum']:
            faults.append(f"{where} is above {schema['maximum']}")
    return _sxshape_inside(value, schema, faults, where)

def _sxcoerced(kinds, value):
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
    return value

def _sxshape_inside(value, schema, faults, where):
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

    if 0:

        pass
    if isinstance(value, list):
        return value
    if isinstance(value, (str, dict)) and value:
        return [value]
    return []

def _count(value: Any) -> int | None:

    if 0:

        pass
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

    if 0:

        pass
    if not isinstance(value, str) or not 3 <= len(value.strip()) <= 64 or ' ' in value.strip():
        return False
    return named or bool(re.search('\\d', value))

def _sxlearn_id(rows: list[dict[str, Any]]) -> str | None:
    best = None
    for key in rows[0]:
        values = [row.get(key) for row in rows]
        named = _id_named(str(key))
        if not all((_id_like(v, named) for v in values)):
            continue
        values = [v.strip() for v in values]
        if len(rows) > 1 and len(set(values)) < len(values):
            continue
        score = (named, sum((len(v) for v in values)) / len(values))
        if best is None or score > best[0]:
            best = (score, key)
    return best[1] if best else None

def _sxin_rows(node: Any, ident: str, depth: int=0) -> bool:
    if depth > 5:
        return False
    if isinstance(node, list):
        return any((isinstance(v, dict) and ident in [str(x).strip() for x in v.values() if isinstance(x, str)] for v in node)) or any((_sxin_rows(v, ident, depth + 1) for v in node))
    if isinstance(node, dict):
        return any((_sxin_rows(v, ident, depth + 1) for v in node.values()))
    return False

def _llm_within(seconds: float) -> ProxyClient:

    if 0:

        pass
    if seconds >= 50:
        return _llm
    limit = max(5, int(seconds) // 5 * 5)
    if limit not in _llm_short:
        _llm_short[limit] = ProxyClient(timeout=limit, max_retries=1, retry_delay=1)
    return _llm_short[limit]

def _sxfact_block(node: Any) -> dict[str, Any] | None:
    if not isinstance(node, dict):
        return None
    best = None
    for value in node.values():
        if isinstance(value, dict) and len(value) >= 2:
            scalars = {k: v for k, v in value.items() if isinstance(v, (str, int, float)) and (not isinstance(v, bool))}
            if len(scalars) >= 2 and (best is None or len(scalars) > len(best)):
                best = scalars
    return best

def _sxrow_verdicts(got: Any) -> dict[str, tuple[int, bool]] | None:
    if not isinstance(got, dict):
        return None
    rows = got.get('rows')
    if isinstance(rows, list):
        rows = {str(v.get('id')): v for v in rows if isinstance(v, dict)}
    if isinstance(rows, dict):
        out: dict[str, tuple[int, bool]] = {}
        for ident, v in rows.items():
            if isinstance(v, dict):
                breaks = v.get('breaks') is True or str(v.get('breaks')).strip().lower() == 'true'
                out[str(ident)] = (max(0, _count(v.get('met')) or 0), breaks)
        return out
    return _sxcompact_verdicts(got)

def _sxcompact_verdicts(got):
    breaks, met = (got.get('breaks'), got.get('met'))
    if breaks is None and met is None:
        return None
    if not isinstance(breaks, (list, type(None))) or not isinstance(met, (dict, type(None))):
        return None
    out = {str(ident): (max(0, _count(n) or 0), False) for ident, n in (met or {}).items()}
    for ident in breaks or []:
        out[str(ident)] = (0, True)
    return out

def _soft(fallback: Any) -> Any:

    if 0:

        pass

    def wrap(method: Any) -> Any:

        def guarded(self: Any, *args: Any, **kwargs: Any) -> Any:

            if 0:

                pass
            try:
                return method(self, *args, **kwargs)
            except Exception as exc:
                self.trace.append({'kind': 'soft_crash', 'where': method.__name__, 'error': f'{type(exc).__name__}: {exc}'[:300]})
                return fallback() if callable(fallback) else fallback
        return guarded
    return wrap

class _Stamped(list):

    def __init__(self, clock: Any):
        super().__init__()
        self.clock = clock

    def append(self, entry: dict[str, Any]) -> None:

        if 0:

            pass
        entry.setdefault('at', round(self.clock(), 1))
        super().append(entry)

def _sxfiller(spec: dict[str, Any]) -> Any:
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

    if 0:

        pass
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return [node] if isinstance(node, str) else []

def _says(node: Any, text: str) -> bool:

    if 0:

        pass
    if isinstance(node, dict):
        return any((_says(v, text) for v in node.values()))
    if isinstance(node, list):
        return any((_says(v, text) for v in node))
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

class _ScanJob:

    def __init__(self, number: int, tool: str, base: dict[str, Any], field: str, room: int, values: list[str], forms: dict[str, list[str]], tried: set[str]):
        self.number, self.tool, self.base, self.field, self.room = (number, tool, base, field, room)
        self.values = values
        self.forms = forms
        self.tried = tried
        self.spent = 0
        self.gained = 0
        self.refused = False
        self.issued = False
        self.counts: dict[str, int] = {}

class _Cover:

    def __init__(self, tool: str, args: dict[str, Any], mark: str):
        self.tool, self.args, self.mark = (tool, args, mark)
        self.count: int | None = None
        self.ids: list[str] = []
        self.sx_known = 0
        self.size = 0
        self.next: dict[str, Any] | None = None
        self.ends = False
        self.reach = 0
        self.items: set[int] = set()
        self.sx_labels: dict[int, set[str]] = {}
        self.cap: float | None = None
        self.plain = mark
        self.said = ''
        self.step = 0

    def unread(self) -> int:
        return max(0, self.count - self.sx_known) if self.count is not None else 0

    def whole(self) -> bool:
        return self.count is not None and self.sx_known >= self.count

    def pages_left(self) -> int:

        if 0:

            pass
        rest = max(0, (self.count or 0) - len(self.ids))
        return -(-rest // self.size) if self.size else rest
LONG_TASK = 60

class _Limits:

    def __init__(self, steps: int=0) -> None:
        self.task_seconds = 300.0
        self.held_questions = 1
        self.held_min_questions = 2
        self.list_pair = 2
        self.list_last = 3
        self.list_wide = 4
        self.wide_msgs = 4
        self.list_short = 3
        self.set_times(steps)
        self.ask_turns = 2
        self.set_routine_steps()
        self.follow_min = steps * 30 // 97 if 0 < steps < LONG_TASK else 30
        self.open_min_steps = 20
        self.late_steps = 8
        self.held_steps = 4
        self.open_share = 5
        self.early_share = 5
        self.open_later = 2
        self.auto_pages = 6
        self.sx_early_pages = 7
        self.crash_turns = 3
        self.sx_open_each = 6
        self.scan_rounds = 2
        self.scan_page_new = 5
        self.scan_fit_words = 4
        self.count_probes = 3
        self.count_pages = 4
        self.decline_holds = 2
        self.shelf_probes = 2
        self.hit_opens = 2
        self.mode_probes = 2
        self.single_words = 4
        self.single_pages = 8
        self.single_fill = 20
        self.single_rows = 64
        self.single_opens = 3
        self.stated_steps = 16 if steps >= LONG_TASK else 10
        self.single_deep = 2 if steps >= LONG_TASK else 1
        self.deep_search = 5
        self.deep_episode = max(8, steps // 8)
        self.deep_spread = 14
        self.item_reserve = 2
        self.deep_pages = 3
        self.status_kept = steps < LONG_TASK
        self.several_asked = steps >= LONG_TASK
        self.narrow_words = 3
        self.scan_fit_opens = 4
        self.gate_rounds = 3
        self.cheaper_opens = 3
        self.rank_opens = 2
        self.rows_judged = 24
        self.rows_chars = 1200
        self.early_line_share = 3
        self.revise_reads = 2
        self.early_trails = 3
        self.widen_each = 6
        self.widen_head = 3 if 0 < steps < LONG_TASK else 4
        self.link_searches = 3
        self.link_combos = 64
        self.late_checks = 2
        self.cheaper_review = 5
        self.parts_series = 3
        self.enum_rows = 72
        self.scan_whole = 49
        self.stem_pages = 8
        self.scan_forms = 2
        self.word_idle = 3
        self.word_dry = 2
        self.fit_deep = 8
        self.code_probes = 3
        self.link_checks = 3
        self.follow_hops = 8
        self.follow_ahead = 3
        self.shop_pages = 99
        self.shop_asks = 3
        self.shop_probes = 2
        self.view_cap = 4
        self.reopen_notes = 2
        self.rush_calls = 2
        self.pace_floor = 1.0
        self.wait_stretch = 1.2
        self.last_facts_room = 5
        self.miss_turns = 2
        self.again_calls = 10
        self.again_spend = 0.01
        self.stated_steps_floor = 10
        self.no_cart_share = 2
        self.sx_set_keeps(steps)
        self.prompt_cap = 90000
        self.hand_chars = 20000
        self.set_sweep_limits()

    def set_times(self, steps):
        self.time_margin = 20.0
        self.call_floor = 6.0
        self.ask_by = 165.0
        self.question_by = 210.0
        self.wind_down = 175.0 if steps >= LONG_TASK else 200.0
        self.last_turn = 240.0 if steps >= LONG_TASK else 255.0
        self.empty_room = 12.0
        self.late_by = 190.0
        self.half_time = 130.0
        self.scan_by = 200.0
        self.scan_grace = 25.0
        self.scan_after_refusal = 232.0
        self.brief_by = 120.0
        self.brief_gap = 10.0
        self.outage_by = 150.0
        self.audit_room = 45.0
        self.waits = (4, 10, 20, 35)
        self.wait_total = 45
        self.env_gap = 0.25
        self.open_gap = 0.5
        self.calm_after = 40.0
        self.calm_gap = 0.0
        self.spend_soft = 0.055
        self.spend_hard = 0.078
        self.heavy_room = 0.02
        self.all_calls = _CALL_CAP
        self.loop_calls = 42

    def set_routine_steps(self):
        self.scan_steps = 24
        self.follow_steps = 999
        self.shop_steps = 999
        self.follow_plan = 48
        self.fix_steps = 7
        self.scan_keep = 10
        self.follow_keep = 12
        self.fix_keep = 5
        self.value_keep = 8
        self.short_keep = 8
        self.mode_keep = 6
        self.decline_keep = 3
        self.code_probe_keep = 8
        self.trail_room = 15
        self.value_room = 12

    def sx_set_keeps(self, steps):
        self.open_keep = 1
        self.auto_batch = 2
        self.auto_keep = 12
        self.wider_keep = 14
        self.wider_each = 2
        self.last_page_keep = 4
        self.widen_keep = 12
        self.widen_first_keep = min(22, steps * 11 // 20) if 0 < steps < LONG_TASK else 22
        self.widen_more_keep = min(30, steps * 3 // 4) if 0 < steps < LONG_TASK else 30
        self.open_rows_keep = 5
        self.ask_keep = 8
        self.ask_after = 8
        self.ask_share = 4
        self.question_keep = 6
        self.trail_cap = 6
        self.trail_cap_tight = 4
        self.trail_cap_steps = 15
        self.gate_steps = 2
        self.fix_calls_keep = 3
        self.reread_keep = 5
        self.swap_few = 6
        self.cart_facts_keep = 3
        self.fill_cart_keep = 3
        self.last_facts_steps = 3
        self.blind_buy_steps = 2
        self.hold_steps = 2
        self.hold_keep = 3
        self.line_hold_keep = 2
        self.cart_view_keep = 5
        self.refuse_trail_keep = 5
        self.refuse_block_keep = 4
        self.judged_fill_tries = 3
        self.late_refuse_steps = 5
        self.push_share = 3
        self.chain_facts_keep = 6
        self.single_line_keep = 3
        self.near_holds = 2
        self.near_names = 3
        self.near_open_steps = 3
        self.group_steps = 16
        self.group_first = 2 if steps >= LONG_TASK else 1

    def set_sweep_limits(self):

        if 0:

            pass
        self.link_shop_pages = 99
        self.link_shop_keep = 1
        self.link_pick_rows = 40
        self.values_first = True
        self.values_words = 6
        self.values_shop_steps = 16
        self.values_follow_steps = 48
        self.values_shop_pages = 8
MODEL_LANES = 4
_CALL_CAP = 40
_INFERENCE_HARD = 4.85
_INFERENCE_TIGHT = 4.55
_LANE_ORDER = (SONNET_MODEL, STRONG_MODEL, CHEAP_MODEL)
_LANE_SHORT_PAUSE = (0.14, 0.32)

class _SpendGuard:

    def __init__(self, hard: float, tight: float) -> None:
        self.hard = hard
        self.tight = tight
        self.billed = 0.0
        self.guess = 0.0
        self.blocked_roles: set[str] = set()

    def note(self, usd: Any, model: str, prompt_chars: int) -> None:
        if isinstance(usd, (int, float)) and (not isinstance(usd, bool)):
            self.billed += float(usd)
            return
        unit = 0.0048 if model == SONNET_MODEL else 0.0036 if model == STRONG_MODEL else 0.00095
        self.guess += unit * max(1.0, prompt_chars / 3500.0)

    @property
    def total(self) -> float:
        return self.billed + self.guess

    def over_tight(self) -> bool:
        return self.total >= self.tight

    def over_hard(self) -> bool:
        return self.total >= self.hard

    def block_role(self, role: str) -> None:
        self.blocked_roles.add(role)

    def role_ok(self, role: str) -> bool:
        if self.over_hard():
            return role in {'loop', 'brief', 'forbid', 'check', 'gate'}
        if self.over_tight() and role in {'audit', 'rows', 'check.judges', 'trail', 'plan', 'swap'}:
            return False
        return role not in self.blocked_roles

def _lane_expand(seeds: tuple[str, ...] | list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for seed in seeds:
        if seed in _LANE_ORDER:
            start = _LANE_ORDER.index(seed)
            for lane in _LANE_ORDER[start:]:
                if lane not in seen:
                    seen.add(lane)
                    out.append(lane)
        elif seed not in seen:
            seen.add(seed)
            out.append(seed)
    for lane in _LANE_ORDER:
        if lane not in seen:
            seen.add(lane)
            out.append(lane)
    return out

def _passing_status(sx_status: Any) -> bool:
    return sx_status is None or sx_status in (402, 408, 425, 429) or (isinstance(sx_status, int) and sx_status >= 500)

def _part(method: Any) -> Any:

    if 0:

        pass
    name = method.__name__

    def within(self: Any, *args: Any, **kwargs: Any) -> Any:

        if 0:

            pass
        self.scope.append(name)
        try:
            return method(self, *args, **kwargs)
        finally:
            self.scope.pop()
    within.__name__ = name
    return within

class _Call:

    def __init__(self, models: tuple[str, ...], tokens: int, settings: dict[str, dict[str, Any]] | None=None):
        self.models = models
        self.tokens = tokens
        self.settings = settings or {}
CALLS: dict[str, _Call] = {}

def _register(kind: str, models: tuple[str, ...], tokens: int, settings: dict[str, dict[str, Any]] | None=None) -> None:

    if 0:

        pass
    CALLS[kind] = _Call(models, tokens, settings)
_register('loop', (LIGHT, SPARE), 6000, {LIGHT: {'reasoning': {'effort': LOOP_EFFORT}}})
_register('brief', (LIGHT,), 4000, {LIGHT: {'reasoning': {'effort': BRIEF_EFFORT}}})
_register('forbid', (LIGHT,), 600, {LIGHT: {'reasoning': {'effort': FORBID_EFFORT}}})
_register('brief.dear', (LIGHT, HEAVY), 2500)
_register('brief.shelf', (LIGHT, HEAVY), 2500)
_register('brief.late', (LIGHT, HEAVY), 2500)
_register('brief.ends', (LIGHT, HEAVY), 1500)
_register('unmix', (LIGHT, HEAVY), 1500)
_register('firmness', (HEAVY, LIGHT), 1500)
_register('shape', (LIGHT, HEAVY), 2500)
_register('note', (LIGHT, SPARE), 2500)
_register('dropped', (LIGHT, SPARE), 2500)
_register('plan', (LIGHT, HEAVY), 6000, {HEAVY: {'reasoning': {'effort': PLAN_EFFORT}}, LIGHT: {'reasoning': {'effort': PLAN_EFFORT}}})
_register('hear', (LIGHT, HEAVY), 2500)
_register('sense', (LIGHT,), 2500)
_register('rehear', (LIGHT, HEAVY), 2500)
_register('trail', (LIGHT, HEAVY), 8000, {LIGHT: {'reasoning': {'effort': TRAIL_EFFORT}}})
_register('link_pick', (HEAVY, LIGHT), 600)
_register('gate', (LIGHT, HEAVY), 3500)
_register('fitwords', (LIGHT,), 600)
_register('check', (LIGHT,), 5000, {LIGHT: {'reasoning': {'effort': CHECK_EFFORT}}})
_register('check.judges', (HEAVY, LIGHT), 3000)
_register('swap', (LIGHT, HEAVY), 3500)
_register('rows', (LIGHT,), 3000, {LIGHT: {'reasoning': {'effort': ROWS_EFFORT}}})
_register('audit', (LIGHT,), AUDIT_TOKENS, {LIGHT: {'reasoning': {'effort': AUDIT_EFFORT}}})
_register('audit.dear', (HEAVY, LIGHT), 4000, {HEAVY: {'reasoning': {'effort': AUDIT_DEAR_EFFORT}}})

def _request(kind: str, model: str, messages: list[dict[str, Any]], max_tokens: int, tools: list[dict[str, Any]] | None) -> dict[str, Any]:
    sent = messages
    if model.startswith('anthropic/') and len(messages) > 1:
        sent = _sxcache_marked(messages, kind)
    body: dict[str, Any] = {'model': model, 'messages': sent, 'max_tokens': max_tokens, 'temperature': 0}
    if tools:
        body['tools'] = tools
        body['tool_choice'] = 'auto'
    body.update(CALLS[kind].settings.get(model) or {})
    return body

def _sxcache_marked(messages, kind):
    last = len(messages) - 1
    if kind == 'loop' and messages[last].get('role') == 'user':
        last -= 1
        while last > 0 and (not (isinstance(messages[last].get('content'), str) and messages[last]['content'])):
            last -= 1
    sent = []
    for index, message in enumerate(messages):
        content = message.get('content')
        if isinstance(content, str) and content:
            block: dict[str, Any] = {'type': 'text', 'text': content}
            if index in (0, last):
                block['cache_control'] = {'type': 'ephemeral'}
            message = dict(message, content=[block])
        sent.append(message)
    return sent

def _fit_lists(lists: list[list[str]], room: int) -> list[int]:

    if 0:

        pass
    size = sum((len(line) + 1 for lines in lists for line in lines))
    left = [0] * len(lists)
    while size > room and any(lists):
        at = max(range(len(lists)), key=lambda n: len(lists[n]))
        size -= len(lists[at].pop()) + 1
        left[at] += 1
    return left

def _sized(messages: list[dict[str, Any]]) -> int:

    if 0:

        pass
    return sum((len(_dump(m.get('content'))) for m in messages))

def _used(data: Any) -> dict[str, Any]:

    if 0:

        pass
    try:
        row = _usage_row(data)
        return {k: v for k, v in row.items() if isinstance(v, (int, float, str)) and (not isinstance(v, bool))}
    except Exception:
        return {}

def _usage_row(data):

    if 0:

        pass
    usage = data.get('usage') or {}
    inside = usage.get('prompt_tokens_details') or {}
    outside = usage.get('completion_tokens_details') or {}
    row = {'in': usage.get('prompt_tokens'), 'cached': inside.get('cached_tokens'), 'written': inside.get('cache_write_tokens'), 'out': usage.get('completion_tokens'), 'thought': outside.get('reasoning_tokens'), 'usd': usage.get('cost'), 'end': data['choices'][0].get('finish_reason')}
    return row

class _Ticket:

    def __init__(self, kind: str, model: str, body: dict[str, Any], where: str, at: float):
        self.kind, self.model, self.body, self.where, self.at = (kind, model, body, where, at)
        self.result: Any = None
        self.fault: BaseException | None = None
        self.began = 0.0
        self.ended = 0.0
        self.done = threading.Event()

class _ModelLane:

    def __init__(self, lanes: int=MODEL_LANES):
        self.free = threading.Semaphore(lanes)

    def send(self, ticket: _Ticket, seconds: float) -> _Ticket:
        client = _llm_within(seconds)
        ticket.began = time.monotonic()
        threading.Thread(target=self.carry, args=(ticket, client), daemon=True).start()
        return ticket

    def carry(self, ticket: _Ticket, client: ProxyClient) -> None:

        if 0:

            pass
        try:
            with self.free:
                ticket.result = client.post_verbose('/inference/chat/completions', ticket.body)
                ticket.ended = time.monotonic()
        except BaseException as exc:
            ticket.fault = exc
        finally:
            ticket.done.set()

    def wait(self, ticket: _Ticket) -> Any:

        if 0:

            pass
        ticket.done.wait()
        if ticket.fault is not None:
            raise ticket.fault
        return ticket.result

class _EnvLane:

    def __init__(self, binding: dict[str, Any], finished: bool, log: Any, gap: float, calm_after: float=1000000000.0, calm_gap: float=0.0, deadline: float | None=None):
        self.calm_at = time.monotonic() + calm_after
        self.deadline = deadline
        self.calm_gap = calm_gap
        self.binding = dict(binding)
        self.step = 0
        self.finished = finished
        self.broke = False
        self.gap = gap
        self.spent = 0.0
        self.count = 0
        self.at = 0.0
        self.paused = 0.0
        self.log = log
        self.open_groups()

    def open_groups(self):

        if 0:

            pass
        self.ahead: list[dict[str, Any]] = []
        self.kept: list[tuple[dict[str, Any], dict[str, Any]]] = []
        self.groups = True
        self.grouped = 0
        self.unused = 0
        self.proved: set[str] = set()
        self.bad: set[str] = set()

    def sx_foresee(self, actions: list[dict[str, Any]]) -> None:
        if self.groups and (not self.kept) and (not self.finished):
            self.ahead = actions if len(actions) > 1 and actions[0]['name'] not in self.bad else []

    def as_if(self, later: int, rule: Any, *args: Any) -> Any:

        if 0:

            pass
        self.step += later
        try:
            return rule(*args)
        finally:
            self.step -= later

    def drop(self, count: int) -> None:

        if 0:

            pass
        gone, self.kept = (self.kept[:count], self.kept[count:])
        if gone:
            self.unused += len(gone)
            self.bad.add(gone[0][0]['name'])
            self.step = gone[-1][1]['step']
            self.finished = self.finished or any((data.get('finished') for _, data in gone))
            self.log({'kind': 'ahead_unused', 'steps': len(gone)})

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        return self._post_env_action(name, args)

    def _post_env_action(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        action = {'name': name, 'args': args}
        if self.kept:
            self.drop(next((n for n, (sx_known, _) in enumerate(self.kept) if sx_known == action), len(self.kept)))
            if self.kept:
                _, data = self.kept.pop(0)
                self.step = data['step']
                if data.get('finished'):
                    self.finished = True
                if not self.kept:
                    self.proved.add(name)
                return data
            if self.finished:
                return None
        group = self.ahead if self.ahead and self.ahead[0] == action else []
        self.ahead = []
        payload = dict(self.binding)
        payload['step'] = self.step + 1
        payload['actions' if group else 'action'] = group or action
        self.keep_gap()
        for _ in range(4):
            began = time.monotonic()
            result = _env.post_verbose('/environment/call', payload)
            self.spent += time.monotonic() - began
            self.count += 1
            if isinstance(result.data, dict):
                data = result.data
                seen = data.get('observations')
                if group and isinstance(seen, list) and seen:
                    data = self.keep_group(data, seen, group)
                else:
                    self.step = data['step'] if isinstance(data.get('step'), int) else self.step + 1
                if data.get('finished'):
                    self.finished = True
                return data
            error = result.error or {}
            sx_status = error.get('status')
            body = str(error.get('body') or '')
            self.log({'kind': 'env_fail', 'status': sx_status, 'body': body[:200]})
            if sx_status == 409:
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
            if group and sx_status in (400, 422):
                self.groups = False
                group = []
                del payload['actions']
                payload['action'] = action
                continue
            if sx_status in (400, 401, 402, 403, 404, 422):
                if sx_status == 402:
                    self.broke = True
                return None
        return None

    def keep_gap(self):

        if 0:

            pass
        rest = self.at + (self.gap if time.monotonic() < self.calm_at else self.calm_gap) - time.monotonic()
        if rest > 0:
            self.paused += rest
            time.sleep(rest)
        self.at = time.monotonic()

    def keep_group(self, data, seen, group):
        last = data['step'] if isinstance(data.get('step'), int) else self.step + len(seen)
        self.grouped += 1
        self.kept = [(sx_known, {'observation': shown, 'finished': bool(data.get('finished')) and n == len(seen) - 1, 'step': last - len(seen) + 1 + n, 'replayed': data.get('replayed')}) for n, (sx_known, shown) in enumerate(zip(group, seen))]
        _, data = self.kept.pop(0)
        self.step = data['step']
        return data

class Runtime:

    def __init__(self, problem: dict[str, Any]):
        environment = problem['environment']
        self.view = environment['policy_view']
        self.request = str(self.view.get('query') or '')
        self.read_tools()
        steps = _count(self.view.get('max_steps'))
        if steps is None and isinstance(self.view.get('max_steps'), float):
            steps = int(self.view['max_steps'])
        self.max_steps = steps if steps and steps > 0 else 30
        self.limits = _Limits(self.max_steps)
        self.start_counts()
        self.env = _EnvLane(environment['binding'], bool(self.view.get('finished')), self.trace.append, self.limits.env_gap, self.limits.calm_after, self.limits.calm_gap, self.started + self.limits.task_seconds)
        self.models = _ModelLane()
        for part in (Request, Catalog, Search, Interview, Chains, Follow, Cart, Ending, PickDesk, Loom):
            part._state(self)

    def read_tools(self):

        if 0:

            pass
        self.tools = [t for t in self.view.get('tools') or [] if isinstance(t, dict) and isinstance(t.get('function'), dict) and isinstance(t['function'].get('name'), str)]
        self.schemas = {t['function']['name']: t['function'].get('parameters') if isinstance(t['function'].get('parameters'), dict) else {'type': 'object', 'properties': {}} for t in self.tools}

    def start_counts(self):
        self.started = time.monotonic()
        self.no_credit = False
        self.waited = 0
        self.misses = 0
        self.cost = 0.0
        self.model_paid: dict[str, list[float]] = {}
        self.thin = THIN
        self.replies: dict[tuple[str, str], str] = {}
        self.loop_seen: tuple[int, int] | None = None
        self.tail_size = 0
        self.status_at = -1
        self.calls = 0
        self.loop_calls = 0
        self.trace: list[dict[str, Any]] = _Stamped(self.clock)
        self.scope: list[str] = []
        self.model_rows: list[dict[str, Any]] = []
        self.step_rows: list[list[Any]] = []
        self.spend_guard = _SpendGuard(_INFERENCE_HARD, _INFERENCE_TIGHT)

    @property
    def step(self) -> int:
        if 0:
            pass
        return self.env.step

    @property
    def finished(self) -> bool:
        if 0:
            pass
        return self.env.finished

    @property
    def broke(self) -> bool:
        if 0:
            pass
        return self.env.broke

    def left(self) -> int:

        if 0:

            pass
        return self.max_steps - self.step

    def clock(self) -> float:

        if 0:

            pass
        return time.monotonic() - self.started

    def model_room(self) -> float:

        if 0:

            pass
        return self.limits.task_seconds - self.limits.time_margin - self.clock()

    def rushed(self) -> bool:

        if 0:

            pass
        pace = self.env.spent / self.env.count if self.env.count else 1.0
        return self.model_room() <= self.limits.rush_calls * max(pace, self.limits.pace_floor)

    def msgs_free(self) -> int:

        if 0:

            pass
        return self.msg_limit - self.msg_used - max(0, self.reserve - self.gate_msgs) - self.held

    def tail(self) -> int:

        if 0:

            pass
        talk = any((p['when'] == 'order' and p['messages'] > 0 for p in self.process))
        return 2 if talk and self.msg_used < self.msg_limit and self.gate_due('order') else 1

    def heavy_guess(self, prompt: str) -> float:

        if 0:

            pass
        paid, chars = self.model_paid.get(HEAVY) or (0.0, 0)
        return max(self.limits.heavy_room, paid / chars * len(prompt)) if chars else self.limits.heavy_room

    def judges(self, limit: float | None=None) -> list[str]:
        if self.spend_guard.over_hard():
            return []
        if limit is None:
            limit = self.limits.spend_soft
        if self.spend_guard.over_tight():
            limit = min(limit, self.limits.spend_soft * 0.65)
            return [LIGHT] if self.cost <= limit else []
        # Keep Sonnet near ~20% of spend: escalate only while under a narrow band.
        sonnet_band = min(limit, self.limits.spend_soft * 0.22)
        if self.cost <= sonnet_band and self.cost + self.limits.heavy_room <= self.limits.spend_hard:
            return [HEAVY, LIGHT]
        return [LIGHT] if self.cost <= self.limits.spend_hard else []

    def call_cap_hit(self) -> bool:
        return self.calls >= min(self.limits.all_calls, _CALL_CAP)

    def spend_allows(self, role: str) -> bool:
        return self.spend_guard.role_ok(role.split('.')[0] if '.' in role else role)

    def where(self) -> str:

        if 0:

            pass
        return self.scope[0] + ('>' + self.scope[-1] if len(self.scope) > 1 else '') if self.scope else ''

    def think(self, kind: str, messages: list[dict[str, Any]], models: list[str] | None=None, max_tokens: int | None=None, tools: list[dict[str, Any]] | None=None) -> dict[str, Any] | None:
        call = CALLS[kind]
        seeds = call.models if models is None else tuple(models)
        if not self.spend_allows(kind):
            self.trace.append({'kind': 'spend_skip', 'call': kind, 'at': round(self.clock(), 1)})
            return None
        tokens = call.tokens if max_tokens is None else max_tokens
        for model in _lane_expand(seeds):
            message = self._think_on_lane(kind, model, messages, tokens, tools)
            if message is not None:
                return message
            if self.no_credit:
                return None
        return None

    def _think_on_lane(self, kind: str, model: str, messages: list[dict[str, Any]], max_tokens: int, tools: list[dict[str, Any]] | None) -> dict[str, Any] | None:
        sx_status: Any = None
        for attempt in range(2):
            if self.call_cap_hit():
                return None
            if self.model_room() < self.limits.call_floor:
                self.trace.append({'kind': 'late_call_skipped', 'at': round(self.clock(), 1)})
                return None
            self.calls += 1
            message, sx_status = self.call_model(kind, model, messages, max_tokens, tools)
            if message is not None:
                return message
            if sx_status == 402:
                self.no_credit = True
                return None
            if attempt == 0 and _passing_status(sx_status):
                pause = _LANE_SHORT_PAUSE[0] + random.random() * (_LANE_SHORT_PAUSE[1] - _LANE_SHORT_PAUSE[0])
                self.waited += pause
                time.sleep(pause)
                continue
            break
        tries = 0
        while _passing_status(sx_status) and tries < len(self.limits.waits) and (not self.call_cap_hit()) and self.model_room() > self.limits.call_floor:
            if self.waited + self.limits.waits[tries] > self.limits.wait_total:
                break
            pause = self.limits.waits[tries] * (0.8 + 0.4 * random.random())
            self.waited += self.limits.waits[tries]
            tries += 1
            time.sleep(pause)
            if self.call_cap_hit():
                break
            self.calls += 1
            message, sx_status = self.call_model(kind, model, messages, max_tokens, tools)
            if message is not None:
                return message
            if sx_status == 402:
                self.no_credit = True
                return None
        return None

    def call_model(self, kind: str, model: str, messages: list[dict[str, Any]], max_tokens: int, tools: list[dict[str, Any]] | None) -> tuple[dict[str, Any] | None, Any]:
        ticket = _Ticket(kind, model, _request(kind, model, messages, max_tokens, tools), self.where(), round(self.clock(), 1))
        return self.sx_account(self.models.send(ticket, self.model_room()), messages)

    def sx_account(self, ticket: _Ticket, messages: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, Any]:
        result = self.models.wait(ticket)
        model = ticket.model
        row: dict[str, Any] = {'at': ticket.at, 'call': ticket.kind, 'model': model, 'part': ticket.where, 'seconds': round(ticket.ended - ticket.began, 2)}
        self.model_rows.append(row)
        data = result.data
        if isinstance(data, dict) and data.get('choices'):
            row.update(_used(data))
            self.note_usage(data, model, ticket, row, messages)
            message = data['choices'][0].get('message') or {}
            if message.get('content') or message.get('tool_calls'):
                return (message, 200)
            row['status'] = 0
            self.trace.append({'kind': 'llm_fail', 'model': model, 'status': 0})
            return (None, 0)
        return self.failed_call(result, data, row, model)

    def note_usage(self, data, model, ticket, row, messages):
        usage = data.get('usage') or {}
        prompt_chars = sum((len(m.get('content')) if isinstance(m.get('content'), str) else len(_dump(m.get('content'))) for m in messages))
        self.spend_guard.note(usage.get('cost'), model, prompt_chars)
        if model == LIGHT and ticket.kind != 'loop' and isinstance(row.get('in'), int) and (row['in'] > 0):
            self.thin = min(self.thin, max(1.0, _sized(messages) / row['in']))
        if ticket.kind == 'loop' and model == LIGHT and isinstance(row.get('in'), int) and (row['in'] > 0):
            self.loop_seen = (row['in'], _sized(messages))
        if isinstance(usage.get('cost'), (int, float)):
            self.cost += float(usage['cost'])
            paid = self.model_paid.setdefault(model, [0.0, 0])
            paid[0] += float(usage['cost'])
            paid[1] += prompt_chars

    def failed_call(self, result, data, row, model):
        error = result.error or {}
        sx_status = error.get('status')
        if isinstance(data, dict) and isinstance(data.get('error'), dict):
            sx_status = _count(data['error'].get('code'))
            error = {'body': data['error'].get('message')}
        row['status'] = sx_status
        self.trace.append({'kind': 'llm_fail', 'model': model, 'status': sx_status, 'body': str(error.get('body') or '')[:200]})
        return (None, sx_status)

    def ask(self, kind: str, prompt: str, models: list[str] | None=None, max_tokens: int | None=None, started: Any=None) -> dict[str, Any] | None:

        if 0:

            pass
        if (kind, prompt) in self.replies:
            self.trace.append({'kind': 'same_prompt', 'call': kind})
            return json.loads(self.replies[kind, prompt])
        return self.ask_models(models, kind, started, prompt, max_tokens)

    def ask_models(self, models, kind, started, prompt, max_tokens):
        seeds = CALLS[kind].models if models is None else tuple(models)
        lanes = _lane_expand(seeds)
        for model in lanes:
            if started is not None and started[0].model == model:
                message, started = (self.sx_account(*started)[0], None)
            else:
                message = self.think(kind, [{'role': 'user', 'content': prompt}], [model], max_tokens)
            got = _reply_obj((message or {}).get('content'))
            if got is not None:
                self.replies[kind, prompt] = json.dumps(got)
                return got
            if message is not None and self.model_rows:
                self.model_rows[-1]['unread'] = True
            if self.broke or self.no_credit or self.call_cap_hit():
                break
        stub = self._lane_json_stub(kind, prompt)
        if stub is not None:
            self.trace.append({'kind': 'lane_json_stub', 'call': kind})
            self.replies[kind, prompt] = json.dumps(stub)
            return stub
        return None

    def _lane_json_stub(self, kind: str, prompt: str) -> dict[str, Any] | None:
        if kind == 'forbid':
            return {'forbidden': []}
        if kind == 'shape':
            return {'rows': None, 'count': None, 'next': None, 'next_arg': None, 'price': None, 'stock': None}
        if kind == 'rows':
            return {'breaks': [], 'met': {}}
        if kind == 'sense':
            return {'checks': []}
        if kind == 'note':
            return {'kind': 'other', 'budget': None, 'add': [], 'drop': [], 'gone': [], 'sold_out': False, 'price_moved': False, 'summary': ''}
        if kind == 'dropped':
            return {'name_words': [], 'wishes': []}
        if kind == 'fitwords':
            return {'device': '', 'part': ''}
        if kind == 'link_pick':
            return {'id': '', 'why': ''}
        if kind == 'firmness':
            return {'quote': '', 'firm': False}
        if kind == 'unmix':
            return {'describe_other': []}
        if kind == 'gate':
            return {'steps': [], 'call': None, 'hold': '', 'needs': []}
        if kind == 'swap':
            return {'fits': [], 'reason': ''}
        if kind == 'check':
            return {'ok': True, 'problems': [], 'better': []}
        if kind == 'audit':
            return {'fits': {}, 'set_aside': [], 'open': [], 'reason': ''}
        if kind == 'trail':
            return {'chains': []}
        if kind == 'brief' or kind.startswith('brief.'):
            return None
        if kind in ('plan', 'hear', 'rehear'):
            return None
        return {}

    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        return self._dispatch_tool_call(name, args)

    def _dispatch_tool_call(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        at, paused, count = (self.clock(), self.env.paused, self.env.count)
        data = self.env.call(name, args)
        self.step_rows.append([self.env.step, round(at, 1), self.where(), name, round(self.clock() - at, 2), round(self.env.paused - paused, 2), self.env.count - count])
        if data is None:
            return None
        if name != self.roles.get('ask'):
            data['observation'] = self.unspelled(name, data.get('observation'))
        self.note_seen(data, name, args)
        return data

    def note_seen(self, data, name, args):
        seen = data.get('observation')
        self.log_read(name, args, seen)
        if name == self.facts_tool() and isinstance(seen, dict) and (not _failed(seen)) and self.ident(seen) and (not _sxfact_block(seen)):
            self.factless.add((name, self.ident(seen)))
        if isinstance(seen, dict) and (not _failed(seen)) and self.ident(seen) and _sxfact_block(seen):
            self.facts_seen.add((name, str(self.ident(seen))))
        if name in self.page_tools() and (not (isinstance(seen, dict) and seen.get('error'))) and (not _failed(seen)):
            shown = _dump(seen)
            for value in args.values():
                named = [v.strip() for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and (not isinstance(value, list) or v.strip() in shown)]
                self.opened.update(named)
                for ident in named:
                    self.views.setdefault(ident, set()).add(name)

    def sx_record(self) -> dict[str, Any]:
        kinds: dict[str, list[Any]] = {}
        for row in self.model_rows:
            self.count_call(kinds, row)
        parts: dict[str, int] = {}
        for row in self.step_rows:
            parts[row[2]] = parts.get(row[2], 0) + 1
        return {'kind': 'calls', 'model': self.model_rows, 'steps': self.step_rows, 'by_call': kinds, 'by_part': parts, 'paused': round(self.env.paused, 2), 'waited': self.waited, 'requests': self.env.count, 'grouped': self.env.grouped, 'ahead_unused': self.env.unused}

    def count_call(self, kinds, row):

        if 0:

            pass
        kind = kinds.setdefault(str(row.get('call')).split('.')[0], [0, 0.0, 0.0])
        kind[0] += 1
        kind[1] = round(kind[1] + (row.get('seconds') or 0.0), 2)
        kind[2] = round(kind[2] + (row['usd'] if isinstance(row.get('usd'), (int, float)) else 0.0), 5)

    def prompt_guess(self) -> int:

        if 0:

            pass
        if not self.loop_seen or not self.loop_seen[1]:
            return 0
        return int(self.loop_seen[0] * (_sized(self.chat) + self.tail_size) / self.loop_seen[1])

    def trim(self) -> None:
        before = self.prompt_guess()
        if before <= self.limits.prompt_cap:
            return
        tools = [i for i, m in enumerate(self.chat) if m.get('role') == 'tool']
        self.sx_shorten_older(tools)
        self.trace.append({'kind': 'history_cut', 'guess': before, 'after': self.prompt_guess(), 'replies': len(tools)})

    def sx_shorten_older(self, tools):
        for older in (tools[:max(1, int(len(tools) * CUT_OLDER))], tools[:-2]):
            for index in older:
                content = self.chat[index].get('content') or ''
                if len(content) > 600:
                    ids = re.findall('"([A-Za-z0-9][A-Za-z0-9_\\-:.]{5,40})"', content)
                    ids = [i for i in dict.fromkeys(ids) if i in self.rows][:20]
                    self.chat[index]['content'] = content[:400] + f"...(older result shortened; listings in it: {', '.join(ids)})"
            if self.prompt_guess() <= self.limits.prompt_cap:
                break

class Request:

    def _state(self) -> None:
        self._boot_request = 0
        self.brief: dict[str, Any] = {}
        self.roles: dict[str, str] = {}
        self.items: list[Item] = []
        self.budget: Any = None
        self.msg_limit = 0
        self.msg_used = 0
        self.process: list[dict[str, Any]] = []
        self.forbidden: list[dict[str, Any]] = []
        self.forbid_started: Any = None
        self.reserve = 0
        self.held = 0
        self.spare_kept = False
        self.held_kept = False
        self.version = 0
        self.refs: list[tuple[int, str]] = []
        self.weighed: set[tuple[int, str]] = set()

    def unspelled(self, name: str, observation: Any) -> Any:
        views = {self.roles.get('open'), self.roles.get('offer'), self.roles.get('compare')}
        out = _fold_twins(_sxrestore(observation, page=name in views or name != self.roles.get('search')))
        if name not in views:
            return out
        self.row_keys.update((k for ident, row in self.rows.items() if ident not in self.opened for k in row))
        sx_known = self.row_keys
        if not sx_known:
            return out
        return self.sx_gather_extras(sx_known, out)

    def sx_gather_extras(self, sx_known, out):

        def gathered(sx_record: Any) -> Any:
            if not isinstance(sx_record, dict) or _sxfact_block(sx_record) or (not self.ident(sx_record, True)):
                return sx_record
            extra = {k: v for k, v in sx_record.items() if k not in sx_known and isinstance(v, (str, int, float)) and (not isinstance(v, bool))}
            if len(extra) < RECORD_FIELDS:
                return sx_record
            return {**{k: v for k, v in sx_record.items() if k not in extra}, 'attributes': extra}
        if isinstance(out, dict) and self.ident(out):
            return gathered(out)
        if isinstance(out, dict):
            return {k: [gathered(r) for r in v] if isinstance(v, list) else v for k, v in out.items()}
        return out

    def step_needs_reply(self, step: str) -> bool:

        if 0:

            pass
        tells = re.search(TELL_STEP, step, re.I) or (re.search(SEND_STEP, step, re.I) and re.search(TOTAL_STEP, step, re.I))
        return not (tells and (not re.search(APPROVAL_ASK, step, re.I)) and (not re.search(ASK_STEP, step, re.I)))

    def read_limits(self, brief: dict[str, Any]) -> None:
        self.sx_read_budget(brief)
        limit = _count(brief.get('messages'))
        if limit is not None and limit >= 0:
            self.msg_limit = limit
        elif self.roles.get('ask'):
            self.msg_limit = 3
        steps = _count(brief.get('steps'))
        if steps is not None and self.limits.stated_steps_floor <= steps < self.max_steps:
            self.max_steps = steps
            self.limits = _Limits(steps)
        self.sx_read_process(brief)
        self.sx_keep_messages()
        self.load_forbidden_steps(self.forbid_started)

    def sx_read_budget(self, brief):
        budget = brief.get('budget')
        if isinstance(budget, str) and re.fullmatch('\\s*\\d+(\\.\\d+)?\\s*', budget):
            budget = float(budget)
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and (budget > 0):
            self.budget = budget
        for item in self.items:
            twice = [m for m in item.musts if self.budget is not None and self.sx_price_limit(m) == self.budget]
            if twice:
                item.musts = [m for m in item.musts if m not in twice]
                self.trace.append({'kind': 'price_is_budget', 'item': item.name, 'musts': twice})

    def sx_read_process(self, brief):
        for entry in _items(brief.get('process')):
            if isinstance(entry, dict) and str(entry.get('step') or '').strip():
                when = str(entry.get('when') or '').strip().lower()
                self.process.append({'step': str(entry['step']).strip(), 'when': when if when in ('choose', 'order', 'end') else 'order', 'messages': max(0, _count(entry.get('messages')) or 0), 'reply': self.step_needs_reply(str(entry['step']))})

    def sx_keep_messages(self):
        if self.roles.get('ask'):
            talk = [p['messages'] for p in self.process if p['when'] == 'order' and p['messages']]
            self.reserve = min(max(talk), self.msg_limit) if talk else 0
            again = any((p['when'] == 'order' and p['messages'] and p.get('reply', True) for p in self.process))
            room = self.msg_limit - self.reserve - self.limits.held_questions
            self.held = self.limits.held_questions if again and room >= self.limits.held_min_questions else 0

    def read_items(self, brief: dict[str, Any]) -> dict[int, int]:
        self.sx_items_of_brief(brief)
        became = self.fold_twin_items()
        self.lift_soft_wishes(brief)
        if not self.items:
            self.items = [Item('the requested product', '', 1, [])]
        return became

    def sx_items_of_brief(self, brief):
        for entry in _items(brief.get('items')):
            if not isinstance(entry, dict):
                continue
            quantity = _count(entry.get('quantity'))
            count = quantity if quantity and quantity > 0 else 1
            written = self.written_quantity(str(entry.get('name') or ''))
            if written and written != count:
                self.trace.append({'kind': 'qty_fixed', 'item': str(entry.get('name') or ''), 'brief': count, 'request': written})
                count = written
            musts = [str(m) for m in _items(entry.get('musts')) if m]
            self.items.append(Item(str(entry.get('name') or 'the product'), str(entry.get('shelf') or ''), count, musts))

    def fold_twin_items(self):
        merged: list[Item] = []
        became: dict[int, int] = {}
        for old, item in enumerate(self.items, 1):
            twin = next((m for m in merged if item.shelf.strip() and m.qty == item.qty and (_words(m.shelf) == _words(item.shelf)) and (not any((_words(a.split(':')[0]) == _words(b.split(':')[0]) and _words(a.partition(':')[2]) != _words(b.partition(':')[2]) for a in m.musts for b in item.musts)))), None)
            if twin is None:
                merged.append(item)
                became[old] = len(merged)
            else:
                became[old] = merged.index(twin) + 1
                twin.musts += [m for m in item.musts if m not in twin.musts]
                self.trace.append({'kind': 'items_merged', 'into': twin.name, 'dropped': item.name})
        self.items = merged
        return became

    def pull_task_brief(self) -> dict[str, Any]:
        self.forbid_started = self.start_forbid()
        prompt = self.task_brief_prompt()
        brief = self.ask('brief', prompt) or {}
        brief = self.repair_task_brief(brief, prompt)
        while not brief and (not self.no_credit) and (not self.call_cap_hit()) and (self.clock() < self.limits.brief_by):
            time.sleep(self.limits.brief_gap)
            brief = self.ask('brief.late', prompt) or {}
        if brief:
            self.waited = 0
        return brief

    def task_brief_prompt(self):
        lines = []
        for tool in self.tools:
            fn = tool['function']
            lines.append(f"- {fn['name']}: {fn.get('description', '')} | parameters: {_dump(fn.get('parameters') or {})}")
        prompt = BRIEF + '\nTOOLS:\n' + '\n'.join(lines) + '\n\nREQUEST:\n' + self.request
        if self.view.get('opening') is not None:
            prompt += '\n\nOPENING NOTE FROM THE STORE:\n' + _dump(_clip(self.view.get('opening'), 1500))
        return prompt

    def repair_task_brief(self, brief, prompt):
        if not self.no_credit and (not _items(brief.get('items')) or not isinstance(brief.get('roles'), dict) or (not brief['roles'].get('buy'))):
            brief = self.ask('brief.dear', prompt) or brief
        elif not self.no_credit and self.shared_shelf(brief):
            again = self.ask('brief.shelf', prompt) or {}
            if _items(again.get('items')) and isinstance(again.get('roles'), dict) and again['roles'].get('buy'):
                brief = again
        return brief

    def start_forbid(self) -> tuple[_Ticket, list[dict[str, Any]]] | None:

        if 0:

            pass
        if self.no_credit:
            return None
        messages = [{'role': 'user', 'content': FORBID + '\n\nREQUEST:\n' + self.request}]
        ticket = _Ticket('forbid', LIGHT, _request('forbid', LIGHT, messages, CALLS['forbid'].tokens, None), self.where(), round(self.clock(), 1))
        return (self.models.send(ticket, self.model_room()), messages)

    @_soft(None)
    def load_forbidden_steps(self, started: tuple[_Ticket, list[dict[str, Any]]] | None) -> None:
        if started is None:
            return
        got = self.ask('forbid', started[1][0]['content'], [LIGHT], started=started) or {}
        for entry in _items(got.get('forbidden')):
            if isinstance(entry, dict) and str(entry.get('step') or '').strip():
                self.forbidden.append({'step': str(entry['step']).strip(), 'approval': entry.get('approval') is True})
        self.trace.append({'kind': 'forbidden', 'steps': self.forbidden})

    @_part
    def read_request(self) -> None:
        brief = self.pull_task_brief()
        self.brief = brief
        if brief.get('pick') in ('most', 'least') and re.search(FALLBACK_MEASURE, str(brief.get('pick_measure') or ''), re.I):
            self.trace.append({'kind': 'fallback_pick', 'pick': brief.get('pick'), 'measure': str(brief.get('pick_measure'))[:80]})
            brief['pick'] = 'any'
            brief['pick_measure'] = ''
        roles = brief.get('roles') if isinstance(brief.get('roles'), dict) else {}
        self.roles = {k: v for k, v in roles.items() if isinstance(v, str) and v in self.schemas}
        for key in ('buy_args', 'refuse_args'):
            if not isinstance(brief.get(key), dict):
                brief[key] = {}
        self.sx_split_ends(brief)
        became = self.read_items(brief)
        self.bind_fits(brief, became)
        for lookup in _items(brief.get('lookups')):
            text = str(lookup).strip()
            if not any((text in item.musts for item in self.items)):
                key = _words(text.split(':')[0])
                text = next((m for item in self.items for m in item.musts if _words(m.split(':')[0]) == key), text)
            number = next((n for n, item in enumerate(self.items, 1) if text in item.musts), 1)
            if text:
                self.add_ref(number, text)
        self.unmix()
        self.read_limits(brief)

    def sx_split_ends(self, brief):
        buy, refuse = (self.roles.get('buy'), self.roles.get('refuse'))
        if buy and buy == refuse and (not brief['buy_args'] or not brief['refuse_args'] or brief['buy_args'] == brief['refuse_args']):
            ask = f'The store tool {buy} both checks out and ends without a purchase, depending on its arguments. Its schema: ' + _dump(self.schemas.get(buy)) + '\nReturn ONE JSON object and nothing else: {"buy_args": the fixed arguments that check out, "refuse_args": the fixed arguments that end without a purchase} (only the arguments that choose the mode).'
            fixed = self.ask('brief.ends', ask) or {}
            if isinstance(fixed.get('buy_args'), dict) and isinstance(fixed.get('refuse_args'), dict) and (fixed['buy_args'] != fixed['refuse_args']):
                brief['buy_args'], brief['refuse_args'] = (fixed['buy_args'], fixed['refuse_args'])

    def bind_fits(self, brief, became):

        if 0:

            pass
        for pair in _items(brief.get('fits')):
            if isinstance(pair, dict):
                part, main = (became.get(_count(pair.get('item')) or 0), became.get(_count(pair.get('with')) or 0))
                if part and main and (part != main) and (1 <= part <= len(self.items)) and (1 <= main <= len(self.items)) and ((part, main) not in self.bound):
                    self.bound.append((part, main))

    @_soft(0)
    def written_quantity(self, name: str) -> int:
        if 0:
            pass
        name = name.strip()
        found = set(re.findall('(?<![\\w.])(\\d{1,2})\\s*[x×]\\s+' + re.escape(name) + '(?!\\w)', self.request, re.I)) if name else set()
        return int(next(iter(found))) if len(found) == 1 and int(next(iter(found))) > 0 else 0

    def lift_soft_wishes(self, brief: dict[str, Any]) -> None:
        if len(self.items) != 1:
            return
        wishes = [w.strip() for w in _items(brief.get('wishes')) if isinstance(w, str)]
        moved = [w for w in dict.fromkeys(wishes) if re.fullmatch("[A-Za-z][A-Za-z '/-]{1,30}:\\s*\\S.{0,60}", w) and w not in self.items[0].musts]
        if moved:
            self.items[0].musts += moved
            brief['wishes'] = [w for w in _items(brief.get('wishes')) if not (isinstance(w, str) and w.strip() in moved)]
            self.trace.append({'kind': 'promote', 'musts': moved})

    def add_ref(self, number: int, need: str) -> None:
        if (number, need) not in self.refs and (not self.sx_own_condition(number, need)):
            self.refs.append((number, need))

    def sx_own_condition(self, number: int, need: str) -> bool:
        value = (need.partition(':')[2] or need).lower()
        if not re.search(CONDITION, value) or re.search(POINTING, value):
            return False
        words = lambda text: {_singular(w) for w in re.findall('[a-z0-9]+', text.lower())}
        said = words(value)
        return any((words(item.name) and words(item.name) <= said for other, item in enumerate(self.items, 1) if other != number))

    def source_of(self, number: int, need: str) -> str:

        if 0:

            pass
        if (number, need) in self.refs:
            return SOURCES[2]
        item = self.items[number - 1]
        return SOURCES[1] if need in item.told and need not in item.musts else SOURCES[0]

    def need_codes(self, number: int | None=None) -> list[str]:

        if 0:

            pass
        out: list[str] = []
        for n, need in self.needs_now():
            value = need.split(':', 1)[1].strip() if ':' in need else ''
            if (number is None or n == number) and value and re.fullmatch(FIT_CODE, value) and (value not in out):
                out.append(value)
        return out

    def state_mark(self) -> str:

        if 0:

            pass
        return _dump([self.needs_now(), self.budget, sorted(self.gone)])

    @staticmethod
    def shared_shelf(brief: dict[str, Any]) -> bool:
        if 0:
            pass
        shelves = [_words(str(e.get('shelf') or '')) for e in _items(brief.get('items')) if isinstance(e, dict)]
        shelves = [s for s in shelves if s]
        return len(shelves) != len(set(shelves))

    @_part
    def unmix(self) -> None:
        for number, item in enumerate(self.items, 1):
            pointers = [need for n, need in self.refs if n == number and need in item.musts]
            rest = [m for m in item.musts if m not in pointers]
            if not pointers or not rest:
                continue
            moved = self.ask_unmix(item, pointers, rest)
            if not moved:
                continue
            self.sx_join_pointer(item, moved, pointers, number)

    def ask_unmix(self, item, pointers, rest):

        if 0:

            pass
        prompt = UNMIX + '\n\nREQUEST:\n' + self.request + f'\n\nPRODUCT: {item.name}\nREQUIREMENTS POINTING AT ANOTHER LISTING:\n' + '\n'.join(pointers) + '\nOTHER REQUIREMENTS:\n' + '\n'.join(rest)
        got = self.ask('unmix', prompt) or {}
        moved = [m for m in rest if m in [str(x).strip() for x in _items(got.get('describe_other'))]]
        return moved

    def sx_join_pointer(self, item, moved, pointers, number):
        item.musts = [m for m in item.musts if m not in moved]
        joined = pointers[0] + ' (that listing: ' + '; '.join(moved) + ')'
        item.musts = [joined if m == pointers[0] else m for m in item.musts]
        self.refs = [(n, joined if (n, need) == (number, pointers[0]) else need) for n, need in self.refs]
        self.trace.append({'kind': 'unmix', 'item': number, 'moved': moved})

    def described(self, number: int, need: str) -> bool:
        if need in [m for _, m in self.refs]:
            return False
        prop, _, value = need.partition(':')
        if not prop.strip() or len(re.findall('[a-z0-9]+', value.lower())) < 4 or self.sx_price_limit(need) is not None:
            return False
        if re.search('\\b(?:listing|page|shown|other than|unlike|same as)\\b', value, re.I):
            return False
        return self.told_in_words(number, value, prop)

    def told_in_words(self, number, value, prop):

        if 0:

            pass
        item = self.items[number - 1]
        if any(({w for w in _stem(other.name) if len(w) >= 4} & _stem(value) for other in self.items if other is not item)):
            return False
        read, keys = self.item_keys(number)
        return read >= 3 and (not any((_stem(k) & _stem(prop) for k in keys)))

    def item_keys(self, number: int) -> tuple[int, set[str]]:
        item = self.items[number - 1]
        cat_key = self.sx_category_key()
        keys: set[str] = set()
        read = 0
        for sx_record in self.full.values():
            if cat_key and (not self.owns(item, str(sx_record.get(cat_key) or ''))):
                continue
            block = _sxfact_block(sx_record) or {}
            if block:
                read += 1
                keys |= {_words(k) for k in block}
        return (read, keys)

    def budget_text(self) -> str:

        if 0:

            pass
        scope = 'for each item' if self.brief.get('budget_scope') == 'each' else 'in total'
        return f"at most {self.budget} {self.brief.get('budget_unit') or ''} {scope}".replace('  ', ' ')

    def sx_price_limit(self, need: str) -> float | None:
        prop, _, value = need.partition(':')
        stated = _sxlimits(value)
        if _words(prop) != 'price' or len(stated) != 1 or stated[0][0] != 'at most' or (len(_sxamounts(value)) != 1):
            return None
        number, unit = stated[0][2]
        units = _note_words(self.brief.get('budget_unit') or '')
        return number if number > 0 and (not unit or not units or unit in units) else None

    def price_cap(self, number: int) -> float | None:
        caps = [cap for n, need in self.needs_now() if n == number for cap in [self.sx_price_limit(need)] if cap is not None]
        return min(caps) if caps else None

    def sx_untested(self, number: int, need: str) -> tuple[int, int] | None:
        item = self.items[number - 1]
        prop, colon, value = need.partition(':')
        if need not in item.musts or need in item.told or need in item.dropped or (self.source_of(number, need) != SOURCES[0]):
            return None
        words = set(re.findall('[a-z0-9]+', value.lower()))
        if not colon or not prop.strip() or (not words) or (_words(prop) == 'price') or _codes(value) or re.search(OPEN_NOT + '|' + CONDITION + '|' + POINTING, value, re.I):
            return None
        return self.unseen_proof(number, prop, item, words)

    def unseen_proof(self, number, prop, item, words):
        read, keys = self.item_keys(number)
        if read < 3 or any((_stem(k) & _stem(prop) or _spelled(k) & _spelled(prop) for k in keys)):
            return None
        cat_key = self.sx_category_key()
        mine = lambda row: not cat_key or self.owns(item, str((row or {}).get(cat_key) or ''))
        if any((mine(sx_record) and words <= _text_words(_dump(sx_record)) for sx_record in self.full.values())):
            return None
        searches = 0
        for mark, (_, args) in self.read_args.items():
            if not words <= _text_words(' '.join((v for v in args.values() if isinstance(v, str)))):
                continue
            if any((mine(self.rows.get(ident) or row) for ident, row in self.gather_records(self.read_calls.get(mark)))):
                return None
            searches += 1
        return (read, searches) if searches else None

    @_part
    def open_needs_to_wishes(self) -> str:
        lines = []
        for number, item in enumerate(self.items, 1):
            for need in list(item.musts):
                proof = None if (number, need) in self.weighed else self.sx_untested(number, need)
                if not proof or HEAVY not in self.judges() or self.no_credit:
                    continue
                self.weighed.add((number, need))
                got = self.firmness_need(number, item, need, proof)
                if got.get('firm') is not False:
                    continue
                self.set_aside(item, need, lines, proof)
        if not lines:
            return ''
        self.version += 1
        return '[requirement set aside] ' + '; '.join(lines) + ': it is a wish now, so judge and pick the listings without it.'

    def firmness_need(self, number, item, need, proof):
        keys = ', '.join(sorted(self.item_keys(number)[1]))[:600]
        got = self.ask('firmness', FIRMNESS + '\n\nREQUEST:\n' + self.request + f'\n\nPRODUCT: {item.name}\nREQUIREMENT AS READ: {need}\nATTRIBUTE KEYS OF THE {proof[0]} OPENED LISTINGS OF THAT KIND: {keys}\nSEARCHES NAMING ITS VALUE: {proof[1]}, none showed a listing of that kind') or {}
        self.trace.append({'kind': 'untested', 'item': number, 'need': need, 'opened': proof[0], 'searches': proof[1], 'firm': got.get('firm'), 'quote': str(got.get('quote') or '')[:160]})
        return got

    def set_aside(self, item, need, lines, proof):

        if 0:

            pass
        item.musts = [m for m in item.musts if m != need]
        self.brief['wishes'] = list(_items(self.brief.get('wishes'))) + [need if len(self.items) == 1 else f'{need} (for the {item.name})']
        lines.append(f'"{need}" was read from the request, but none of the {proof[0]} opened {item.name} listings names such a property or states that value, no search for it showed one ({proof[1]} made), and a second reading of the request does not find it firm')

    def sx_ledger(self, sources: bool=False, only: Any=None) -> str:
        parts = []
        self.sx_item_entries(only, sources, parts)
        for part, main in self.bound:
            if only and (not (part in only and main in only)):
                continue
            parts.append(f'fit the request asks for: the {self.items[part - 1].name} (item {part}) must work with the {self.items[main - 1].name} (item {main}) that is bought')
        self.sx_brief_entries(parts)
        for entry in self.process:
            when = {'choose': 'before choosing', 'order': 'at the order (Aura does it when you check out)', 'end': 'at an ending without a purchase (Aura does it then)'}[entry['when']]
            parts.append(f"step the request asks for, {when}: {entry['step']}")
        for entry in self.forbidden:
            parts.append(f"step the request forbids (never do it): {entry['step']}")
        self.sx_facts_entry(parts)
        return '\n'.join(('- ' + p for p in parts))

    def sx_item_entries(self, only, sources, parts):
        many = len(self.items) > 1
        for number, item in enumerate(self.items, 1):
            if only and number not in only:
                continue
            live = [m for m in item.musts + item.told if m not in item.dropped]
            told = [m for m in live if self.described(number, m)]
            needs = [m + self.ref_note(m) + (f' [{self.source_of(number, m)}]' if sources else '') for m in live if m not in told]
            head = f'item {number}: {item.name}' if many else f'item: {item.name}'
            if item.shelf:
                head += f' (store label: {item.shelf})'
            head += f', quantity {item.qty}'
            text = head + '; requirements: ' + ('; '.join(needs) if needs else 'none beyond the kind of product')
            if told:
                text += "; described in the shopper's words, which no listing attribute states (decides nothing): " + '; '.join(told)
            parts.append(text)

    def sx_brief_entries(self, parts):
        brief = self.brief
        if self.budget is not None:
            parts.append('budget: ' + self.budget_text())
        pick = brief.get('pick')
        if pick == 'cheapest':
            parts.append('pick: the cheapest listing that fits (lowest price)')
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

    def sx_facts_entry(self, parts):
        facts = self.facts_tool()
        if facts and (self.facts_from.get(facts) is True or self.roles.get('offer')):
            bare = sorted((t for t in self.page_tools() | {self.roles.get('offer') or ''} if t and self.facts_from.get(t) is False))
            pages = sorted((t for t in self.page_tools() if t != facts))
            parts.append(f'listing attributes come from {facts}' + (f"; {', '.join(bare)} show none" if bare else '') + (f"; a listing's page (what a chain of pages or a page check means) is shown by {' or '.join(pages)}" if pages else ''))

    def aside(self) -> str:
        note = self.open_needs_to_wishes()
        self.sx_status()
        return '\n' + note if note else ''

    def sx_status(self) -> str:
        left = self.left()
        text = f'[Aura] step {self.step} of {self.max_steps} used, {left} left.'
        if self.store_mode == 'single':
            text += STORE_SINGLE
        elif self.id_ordered():
            text += STORE_ORDERED.replace('REACH', str(self.order_reach) if self.order_reach else 'few')
        text = self.pace_text(left, text)
        text = self.sx_tool_text(text)
        text = self.task_text(text)
        if self.notes:
            text += '\n[changes so far] ' + ' | '.join(self.notes[-4:])
        text += '\n[ledger]\n' + self.sx_ledger()
        cart = self.sx_cart_account()
        if cart:
            text += '\n' + cart
        return text

    def pace_text(self, left, text):
        if left <= self.tail() + 1:
            text += ' FINAL STEPS: check out now when the cart holds a line for each item; end without a purchase only when your search showed that an item has no fitting listing (running out of steps does not show that).'
        elif left <= 6 or (left <= len(self.items) + 5 and self.buys == 0):
            text += ' Few steps left: set the cart to the chosen lines and check out now.'
        elif self.buys == 0 and left <= 12:
            text += ' Steps are running low: lock in your picks, fill the cart and check out within the next few steps.'
        elif self.buys == 0 and (not self.cart_touched) and (self.step >= self.max_steps // self.limits.no_cart_share):
            text += " Half the steps are used and the cart is empty: cart each item's fitting listing now (the store may still sell one out)."
        short = self.unheld_items() if self.limits.half_time <= self.clock() < self.limits.wind_down and self.buys == 0 and (left > self.tail() + 1) else []
        if short:
            names = ', '.join((f'item {n} ({self.items[n - 1].name})' if len(self.items) > 1 else self.items[n - 1].name for n in short))
            text += f' Half the time is used and {names} still has no cart line: cart the best fitting listing you have read for each now, then improve the picks only while time remains (an order missing an item earns nothing, and neither does running out of time).'
        if self.clock() >= self.limits.wind_down and left > self.tail() + 1:
            text += ' TIME IS NEARLY UP: set the cart to the chosen lines and check out within the next two turns; an episode that runs out of time earns nothing.'
        return text

    def sx_tool_text(self, text):
        accepted = [t['function']['name'] for t in self.offered()]
        if len(accepted) < len(self.listed()):
            text += ' Only these tools are accepted from here on (a call to any other is refused): ' + ', '.join(accepted) + '.'
        unsaid = [] if self.unsaid_sent else [f'{tool}.{key}' for tool in accepted if tool == self.roles.get('search') for key in self.unsaid_numbers(tool) if key not in ((self.schemas.get(tool) or {}).get('required') or []) and (not any((ok and k == key for (k, _), ok in self.cap_modes(tool).items())))]
        if unsaid:
            text += '\n[not explained by the tool: ' + ', '.join(unsaid[:3]) + '] The tool does not say what this number does (it may be a price ceiling that hides listings). A call that sets it is held once and explained; leave it out to see every row.'
        return text

    def task_text(self, text):
        live = {need for _, need in self.needs_now()}
        lookups = self.unsatisfied_refs(live)
        if lookups and self.buys == 0:
            text += '\n[resolve first: open the listing each of these points at, and every listing its page refers to; the last page gives the value] ' + ' | '.join(lookups[:3])
        if self.leads:
            text += '\n[review candidates: a review found these listings, which appear to fit. Buy the best fitting one; end without a purchase only when each of them clearly fails a requirement (an independent check reads the first of them before such an ending goes through)] ' + ', '.join(self.leads)
        plan = self.sx_fit_plan() if self.bound and self.buys == 0 else ''
        if plan:
            text += '\n' + plan
        return text

    def needs_now(self) -> list[tuple[int, str]]:

        if 0:

            pass
        out = []
        for number, item in enumerate(self.items, 1):
            for need in item.musts + item.told:
                if need not in item.dropped:
                    out.append((number, need))
        return out

    def negated_ref(self, need: str) -> bool:

        if 0:

            pass
        _, _, value = need.partition(':')
        point = re.search(POINTING, value, re.I)
        return bool(re.search(NEGATED, value[:point.start()] if point else value, re.I))

    def forbidden_values(self, number: int) -> list[tuple[str, str]]:

        if 0:

            pass
        refs = self.ref_values
        return [(need.partition(':')[0].strip(), refs[need].strip()) for owner, need in self.needs_now() if owner == number and need in refs and refs[need].strip() and self.negated_ref(need)]

    def ref_note(self, need: str) -> str:

        if 0:

            pass
        refs = self.ref_values
        if need not in refs:
            return ''
        if self.negated_ref(need) and refs[need].strip():
            return f' (the page it points at gives: {refs[need]}; so a listing that states {refs[need]} for this property fails)'
        return f' (the page it points at gives: {refs[need]})'

class CatalogRows:

    def _state(self) -> None:
        self._boot_catalogrows = 0
        self.rows_rev = 0
        self.key_memo: dict[str, tuple[int, Any]] = {}
        self.rows: dict[str, dict[str, Any]] = {}
        self.full: dict[str, dict[str, Any]] = {}
        self.seen_order: list[str] = []
        self.heard: set[str] = set()
        self.unavailable: set[str] = set()
        self.adopted: dict[str, int] = {}
        self.facts_seen: set[tuple[str, str]] = set()
        self.id_key: str | None = None
        self.opened: set[str] = set()
        self.owners_seen: dict[tuple[str, int], int] = {}
        self.price_key: str | None = None
        self.row_keys: set[str] = set()

    def row_ids(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name not in {self.roles.get(job) for job in ('open', 'offer', 'compare', 'cart')} or not self.rows:
            return args
        title = self.title_key()
        if not title:
            return args
        return self.sx_titles_to_ids(name, title, args)

    def sx_titles_to_ids(self, name, title, args):
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def sx_known(value: Any, key: str) -> Any:
            if not isinstance(value, str) or value.strip() in self.rows or (not 3 <= len(value.strip()) <= 30) or (not re.search('\\d', value)) or ('enum' in (props.get(key) or {})):
                return value
            pattern = '(?<![a-z0-9])' + re.escape(value.strip().lower()) + '(?![a-z0-9])'
            hits = [i for i, row in self.rows.items() if re.search(pattern, str(row.get(title) or '').lower())]
            if len(hits) == 1:
                self.trace.append({'kind': 'row_id', 'sent': value, 'id': hits[0]})
                return hits[0]
            return value
        return {key: [sx_known(v, key) for v in value] if isinstance(value, list) else sx_known(value, key) for key, value in args.items()}

    def ident(self, node: Any, in_list: bool=False, depth: int=0) -> str | None:
        if not isinstance(node, dict) or len(node) < 3:
            return None
        if self.id_key and _id_like(node.get(self.id_key), True):
            return node[self.id_key].strip()
        nested = any((isinstance(v, dict) for v in node.values()))
        if not (in_list or depth == 0 or nested):
            return None
        found = _sxlearn_id([node])
        if found and ('id' in str(found).lower() or node[found].strip() in self.rows):
            return node[found].strip()
        return None

    def capture_rows(self, node: list[Any]) -> bool:
        rows = [n for n in node if isinstance(n, dict) and len(n) >= 3]
        if not rows or len(rows) < len(node) / 2:
            return False
        if self.id_key and all((_id_like(r.get(self.id_key), True) for r in rows)):
            return True
        found = _sxlearn_id(rows)
        if found:
            self.id_key = found
            return True
        return False

    def _walk_obs_tree(self, node: Any, depth: int, in_list: bool, walk) -> None:
        walk(node, depth, in_list=in_list)

    def _apply_obs_node(self, node: Any, depth: int, in_list: bool, walk) -> None:
        self._walk_obs_tree(node, depth, in_list, walk)

    def ingest_observation(self, observation: Any) -> None:

        def walk(node: Any, depth: int, in_list: bool=False) -> None:

            if 0:

                pass
            if depth > 6:
                return
            if isinstance(node, dict):
                ident = self.ident(node, in_list, depth)
                if ident:
                    if ident not in self.rows:
                        self.seen_order.append(ident)
                        self.rows[ident] = {}
                    old = self.rows[ident]
                    flips = {k: v for k, v in node.items() if k == self.stock_key} if self.stock_key else node
                    if any((old.get(k) is True and v is False for k, v in flips.items())):
                        self.unavailable.add(ident)
                    elif any((old.get(k) is False and v is True for k, v in flips.items())):
                        self.unavailable.discard(ident)
                    self.rows[ident].update(node)
                    if _sxfact_block(node):
                        self.full[ident] = dict(self.rows[ident])
                    elif ident in self.full:
                        self.full[ident].update(node)
                    return
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                rows = self.capture_rows(node)
                for value in node:
                    walk(value, depth + 1, rows)
        walk(observation, 0)
        self.rows_rev += 1

    def sx_labels(self) -> set[str]:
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

    def sx_category_key(self) -> str | None:
        memo = self.key_memo.get('category')
        if memo and memo[0] == self.rows_rev:
            return memo[1]
        counts: dict[str, set[str]] = {}
        present: dict[str, int] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if isinstance(value, str) and 0 < len(value) <= 40 and (not re.search('\\d{3}', value)):
                    counts.setdefault(key, set()).add(value)
                    present[key] = present.get(key, 0) + 1
        total = max(1, len(self.rows))
        sx_known = self.sx_labels()
        best = None
        for key, values in counts.items():
            if present[key] < 0.8 * total or len(values) > 40:
                continue
            best = self.better_key(values, sx_known, present, key, best)
        self.key_memo['category'] = (self.rows_rev, best[1] if best else None)
        return best[1] if best else None

    def better_key(self, values, sx_known, present, key, best):
        listed = sum((1 for v in values if v.strip().lower() in sx_known)) / len(values)
        mean = sum((len(v) for v in values)) / len(values)
        score = (-listed, len(values), -present[key], -mean)
        if best is None or score < best[0]:
            best = (score, key)
        return best

    def sx_key_table(self) -> list[tuple[str, str, int, list[str]]]:
        cat_key = self.sx_category_key()
        groups: dict[str, dict[str, Any]] = {}
        for ident in self.seen_order:
            sx_record = self.full.get(ident)
            if not sx_record:
                continue
            block = _sxfact_block(sx_record) or {}
            label = str(sx_record.get(cat_key) or 'listings') if cat_key else 'listings'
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
        return self.sx_table_of(groups)

    def sx_table_of(self, groups):
        wanted = self.item_words()
        matched = {label for label in groups if self.label_wanted(label, wanted)}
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
                twin = next((spec for other, spec in kept if self.sx_twins(other, spec, name, slot)), None)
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
        return self.sx_other_property(number, values, name)

    def sx_other_property(self, number, values, name):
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
    def sx_twins(name: str, spec: dict[str, Any], other: str, slot: dict[str, Any]) -> bool:
        a, b = (set(name.split()), set(other.split()))
        if not a or not b or (not a & b):
            return False

        def agree(x: str, y: str) -> bool:

            if 0:

                pass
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
        cat_key = self.sx_category_key()
        groups: dict[str, list[str]] = {}
        for ident in self.seen_order:
            label = str(self.rows[ident].get(cat_key) or '') if cat_key else ''
            groups.setdefault(label, []).append(ident)
        wanted = self.item_words()
        matched = [ids for label, ids in groups.items() if self.label_wanted(label, wanted)]
        pool = matched or list(groups.values())
        return sorted(pool, key=lambda ids: -len(ids))[:max(1, len(self.items))]

    def sx_single_target(self, tool: str | None) -> str | None:
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = _free_texts(props)
        target = next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def price_rank(self, i: str) -> float:

        if 0:

            pass
        return self.price_of(i) if self.price_of(i) is not None else float('inf')

    def priced(self, i: str) -> str:

        if 0:

            pass

        if 0:

            pass
        return f'{i} at {self.price_of(i):g}' if self.price_of(i) is not None else str(i)

    def row_kind(self, ident: str, cat_key: str | None) -> str:

        if 0:

            pass
        return str((self.rows.get(ident) or {}).get(cat_key) or '').strip().lower()

    def underprice_pool(self, cart: list[str], cat_key: str | None, kind: str, price: float) -> list[str]:
        return [i for i in self.seen_order if i not in cart and i not in self.full and self.buyable(i) and (self.row_kind(i, cat_key) == kind) and (self.price_rank(i) < price)]

    def item_words(self) -> list[tuple[str, str, set[str]]]:

        if 0:

            pass
        return [(_words(item.shelf or ''), _words(item.name), {w for w in _stem(item.shelf or '') | _stem(item.name) if len(w) >= 4}) for item in self.items]

    def label_wanted(self, label: str, wanted: list[tuple[str, str, set[str]]]) -> Any:

        if 0:

            pass
        return any((_words(label) in (shelf, name) or {w for w in _stem(label) if len(w) >= 4} & long for shelf, name, long in wanted)) or self.owner_of(label)

    def entry_item(self, entry: dict[str, Any]) -> int:

        if 0:

            pass
        return min(max(1, _count(entry.get('item')) or 1), len(self.items))

    def price_of(self, ident: str) -> float | None:

        if 0:

            pass
        value = (self.rows.get(ident) or {}).get(self.price_key) if self.price_key else None
        return self.price_figure(value)

    def price_figure(self, value):

        if 0:

            pass
        if isinstance(value, dict):
            value = next((v for v in value.values() if isinstance(v, (int, float)) and (not isinstance(v, bool))), None)
        if isinstance(value, str):
            figure = re.fullmatch('\\s*[^\\d\\s]{0,3}\\s?(\\d[\\d,]*(?:\\.\\d+)?)\\s*[A-Za-z]{0,6}\\.?\\s*', value)
            value = float(figure.group(1).replace(',', '')) if figure else None
        return float(value) if isinstance(value, (int, float)) and (not isinstance(value, bool)) else None

    def buyable(self, ident: str) -> bool:

        if 0:

            pass
        if self.sold_out(ident):
            return False
        value = (self.rows.get(ident) or {}).get(self.stock_key) if self.stock_key else None
        if isinstance(value, str) and re.search(STOCK_OUT, value.strip(), re.I):
            return False
        return not (value is False or (isinstance(value, (int, float)) and (not isinstance(value, bool)) and (value <= 0)))

    def gather_records(self, observation: Any) -> list[tuple[str, dict[str, Any]]]:
        if isinstance(observation, dict):
            ident = self.ident(observation)
            if ident:
                return [(ident, observation)]
            found = self.dig_nested_records(observation)
            return found
        if isinstance(observation, list):
            return [(i, r) for r in observation if isinstance(r, dict) for i in [self.ident(r, True)] if i]
        return []

    def dig_nested_records(self, observation):
        found: list[tuple[str, dict[str, Any]]] = []
        for value in observation.values():
            if isinstance(value, list):
                found += [(i, r) for r in value if isinstance(r, dict) for i in [self.ident(r, True)] if i]
            elif isinstance(value, dict):
                inner = self.ident(value, False, 1)
                found += [(inner, value)] if inner else [(i, r) for v in value.values() if isinstance(v, list) for r in v if isinstance(r, dict) for i in [self.ident(r, True)] if i]
        return found

    @_soft(0)
    def item_number(self, ident: str) -> int:
        cat_key = self.sx_category_key()
        label = str((self.rows.get(ident) or self.full.get(ident) or {}).get(cat_key) or '') if cat_key else ''
        return next((n for n, item in enumerate(self.items, 1) if label and self.owns(item, label)), 0)

    def viewed(self, ident: str) -> dict[str, Any] | None:

        if 0:

            pass
        return self.full.get(ident) or (self.rows.get(ident) if ident in self.opened else None)

    @_soft(None)
    def phrase_fit(self, ident: str, number: int) -> bool | None:
        codes = [c.lower() for c in self.need_codes(number)] if number else []
        marks = _sxfit_marks(_dump(self.rows.get(ident) or {}) + ' ' + _dump(self.full.get(ident) or {})) if codes else {}
        return self.stamp_fit(marks, codes)

    def stamp_fit(self, marks, codes):
        works = marks.get('works') or []
        if not works:
            return None
        barred = any((_code_hit(b, c) for b in marks.get('bars') or [] for c in codes))
        return not barred and any((_code_hit(w, c) for w in works for c in codes))

    def drop_misfits(self, ids: list[str], number: int) -> list[str]:
        stated = {i: self.phrase_fit(i, number) for i in ids}
        return sorted((i for i in ids if stated[i] is not False), key=lambda i: 0 if stated[i] else 1)

    def know_prices(self) -> bool:
        for mark in reversed(list(self.read_calls)):
            name = self.read_args[mark][0]
            if self.price_key:
                break
            if name not in self.shapes:
                self.parse_shape(name, self.read_calls[mark])
        return bool(self.price_key)

    def price_ordered(self, observation: Any) -> bool:
        prices = [self.price_of(i) for i, _ in self.gather_records(observation)]
        return len(prices) >= 3 and None not in prices and all((a <= b for a, b in zip(prices, prices[1:])))

    def title_key(self) -> str | None:
        memo = self.key_memo.get('title')
        if memo and memo[0] == self.rows_rev:
            return memo[1]
        cat_key = self.sx_category_key()
        totals = self.sx_text_totals(cat_key)
        ranked = self.title_ordered(totals)
        self.key_memo['title'] = (self.rows_rev, min(ranked)[1] if ranked else None)
        return self.key_memo['title'][1]

    def sx_text_totals(self, cat_key):
        totals: dict[str, list[Any]] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if key != cat_key and isinstance(value, str) and (len(value) <= TITLE_CHARS):
                    slot = totals.setdefault(key, [0, 0, 0, set()])
                    slot[0] += len(value.split())
                    slot[1] += 1
                    slot[2] += len(value)
                    slot[3].add(value)
        return totals

    def title_ordered(self, totals):
        kept = [(slot[2] / slot[1], key, len(slot[3])) for key, slot in totals.items() if slot[1] * 5 >= len(self.rows) * 4 and slot[0] >= slot[1] * 2 and (len(slot[3]) * 2 >= slot[1])]
        most = max((distinct for _, _, distinct in kept), default=0)
        ranked = [(mean, key) for mean, key, distinct in kept if distinct * 10 >= most * 9]
        return ranked

    def rows_of_item(self, number: int) -> int:
        cat_key = self.sx_category_key()
        item = self.items[number - 1]
        return sum((1 for row in self.rows.values() if not cat_key or self.owns(item, str(row.get(cat_key) or ''))))

    def owner_of(self, label: str) -> int:
        if not label:
            return 0
        if label in self.adopted:
            return self.adopted[label]
        sx_known = self.owners_seen.get((label, len(self.items)))
        if sx_known is not None:
            return sx_known
        best = self.nearest_item(label)
        self.owners_seen[label, len(self.items)] = best
        return best

    def nearest_item(self, label):
        words = _words(label)
        long = _roots(label)
        best, top = (0, 0.0)
        for number, item in enumerate(self.items, 1):
            if words == _words(item.shelf or ''):
                score = 3.0
            elif words == _words(item.name):
                score = 2.0
            else:
                mine = _roots(item.shelf or '') | _roots(item.name)
                score = len(long & mine) / max(1, len(long | mine))
            if score > top:
                best, top = (number, score)
        return best

    def owns(self, item: Item, label: str) -> bool:

        if 0:

            pass
        return bool(label) and item in self.items and (self.owner_of(label) == self.items.index(item) + 1 or _words(label) == _words(item.shelf or ''))

    def count_item_records(self, number: int) -> int:
        cat_key = self.sx_category_key()
        item = self.items[number - 1]
        return sum((1 for sx_record in self.full.values() if cat_key and self.owns(item, str(sx_record.get(cat_key) or '')) and _sxfact_block(sx_record)))

    def freeform_lines(self, observation: Any) -> list[str]:
        lines: list[str] = []
        if isinstance(observation, dict) and (not self.ident(observation)):
            self.pull_value_lines(observation, lines)
        return [line for line in lines if line not in self.heard]

    def pull_value_lines(self, observation, lines):
        for key, value in observation.items():
            if isinstance(value, str) and len(value.split()) >= 5:
                lines.append(value)
            elif isinstance(value, list) and value and all((isinstance(v, str) for v in value)):
                lines.extend((v for v in value if len(v.split()) >= 5))
            elif isinstance(value, dict) and (not self.ident(value, False, 1)):
                for inner in value.values():
                    if isinstance(inner, str) and len(inner.split()) >= 6:
                        lines.append(inner)

    def sold_out(self, ident: str) -> bool:

        if 0:

            pass
        return ident in self.unavailable or ident in self.gone

    def item_ids(self, number: int) -> list[str]:
        cat_key = self.sx_category_key()
        item = self.items[number - 1]
        return [i for i in self.seen_order if cat_key and self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))]

    def split_part_shelves(self) -> None:
        cat_key = self.sx_category_key()
        sx_labels = sorted({str(row.get(cat_key) or '').strip() for row in self.rows.values()} - {''}) if cat_key else []
        moved = self.shift_shelves(sx_labels)
        if moved:
            self.owners_seen = {}
            self.fit_cached = None

    def shift_shelves(self, sx_labels):
        moved = False
        for item in self.items:
            name = _roots(item.name)
            if not name or not item.shelf.strip() or (not any((other is not item and _words(other.shelf) == _words(item.shelf) for other in self.items))):
                continue
            if any((other is not item and _roots(other.name) == name for other in self.items)):
                continue
            own = [label for label in sx_labels if _roots(label) == name and _words(label) != _words(item.shelf)]
            if len(own) == 1 and (not any((_words(other.shelf) == _words(own[0]) for other in self.items))):
                self.trace.append({'kind': 'shelf_parted', 'item': item.name, 'from': item.shelf, 'to': own[0]})
                item.shelf = own[0]
                moved = True
        return moved

class CatalogPages:

    def _state(self) -> None:
        self._boot_catalogpages = 0
        self.views: dict[str, set[str]] = {}
        self.tool_keys: dict[str, set[str]] = {}
        self.view_keys: dict[str, tuple[int, set[str]]] = {}
        self.shapes: dict[str, dict[str, Any] | None] = {}
        self.stock_key: str | None = None
        self.read_calls: dict[str, Any] = {}
        self.read_args: dict[str, tuple[str, dict[str, Any]]] = {}
        self.read_at: dict[str, tuple[int, int]] = {}
        self.page_args: dict[str, str] = {}
        self.page_queries: dict[str, set[str]] = {}
        self.page_steps: dict[str, tuple[str, str, int, int, bool, int]] = {}
        self.jump_bad: set[str] = set()

    def log_view(self, name: str, observation: Any) -> None:
        for ident, sx_record in self.gather_records(observation):
            keys = set(sx_record)
            self.tool_keys.setdefault(name, set()).update(keys)
            version, have = self.view_keys.get(ident, (-1, set()))
            self.view_keys[ident] = (self.version, (have if version == self.version else set()) | keys)

    def viewed_before(self, name: str, ident: str) -> bool:
        version, have = self.view_keys.get(ident, (-1, set()))
        keys = self.tool_keys.get(name)
        return bool(keys) and version == self.version and (keys <= have) and (ident not in self.gone)

    @_part
    def parse_shape(self, name: str, observation: Any) -> dict[str, Any] | None:
        if name in self.shapes:
            return self.shapes[name]
        if not isinstance(observation, dict):
            return None
        lists = [k for k, v in observation.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(r, dict) for r in v))]
        if not lists:
            return None
        self.shapes[name] = None
        got = self.infer_shape(lists, observation, name)
        rows = got.get('rows') if got.get('rows') in lists else None
        if not rows:
            return None
        shape = self.shape_keys(observation, rows, name, got)
        self.shapes[name] = shape
        self.price_key = self.price_key or shape['price']
        self.stock_key = self.stock_key or shape['stock']
        self.trace.append({'kind': 'shape', 'tool': name, 'shape': shape})
        return shape

    def infer_shape(self, lists, observation, name):
        sample = {k: v[:3] if k in lists else v for k, v in observation.items()}
        prompt = SHAPE + '\n\nTOOL: ' + name + ' | parameters: ' + _dump(self.schemas.get(name) or {}) + '\n\nRESULT (first rows only):\n' + _dump(_clip(sample, 120))[:4000]
        got = self.ask('shape', prompt) or {}
        return got

    def shape_keys(self, observation, rows, name, got):
        first = observation[rows][0]
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def named(key: Any, where: dict[str, Any]) -> str | None:

            if 0:

                pass
            return key if isinstance(key, str) and key in where else None
        shape = {'rows': rows, 'count': named(got.get('count'), observation), 'next': named(got.get('next'), observation), 'next_arg': named(got.get('next_arg'), props), 'price': named(got.get('price'), first), 'stock': named(got.get('stock'), first)}
        if shape['count'] and (isinstance(observation[shape['count']], bool) or not isinstance(observation[shape['count']], int)):
            shape['count'] = None
        return shape

    def paging(self, name: str, observation: Any) -> tuple[int, int, str, Any] | None:
        shape = self.parse_shape(name, observation)
        if not shape or not shape['count'] or (not shape['next']) or (not shape['next_arg']) or (not isinstance(observation, dict)):
            return None
        return self.page_numbers(shape, observation)

    def page_numbers(self, shape, observation):
        if shape['rows'] not in observation:
            observation = next((v for v in observation.values() if isinstance(v, dict) and shape['rows'] in v), observation)
        rows, count, value = (observation.get(shape['rows']), observation.get(shape['count']), observation.get(shape['next']))
        if not isinstance(rows, list) or not rows or isinstance(count, bool) or (not isinstance(count, int)):
            return None
        if value is not None and (isinstance(value, bool) or not isinstance(value, (str, int))):
            return None
        return (count, len(rows), shape['next_arg'], value)

    def next_page(self, tool: str, args: dict[str, Any], seen: Any) -> dict[str, Any] | None:

        if 0:

            pass
        page = self.paging(tool, seen)
        if not page or page[3] is None:
            return None
        faults: list[str] = []
        args = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
        return None if faults else args

    @_part
    def sx_read_on(self, tool: str, args: dict[str, Any], seen: Any, may_spend: Any, pages: int | None=None) -> tuple[int, bool]:
        spent = 0
        walked = {self.call_mark(tool, args)}
        while not self.finished and (pages is None or len(walked) <= pages):
            before = args
            args = self.next_page(tool, args, seen)
            mark = self.call_mark(tool, args) if args else ''
            if not args or mark in walked:
                break
            walked.add(mark)
            if mark in self.read_calls:
                seen = self.read_calls[mark]
                continue
            if not may_spend(spent):
                break
            self.foresee_pages(tool, before, args, seen, lambda more: may_spend(spent + more), walked, pages)
            reply = self.see(tool, args)
            spent += 1
            if reply is None:
                return (spent, False)
            seen = reply.get('observation')
        return (spent, True)

    def remember_page_step(self, tool: str, arg: str, values: list[Any], size: int) -> None:
        if tool in self.page_steps or len(values) < 2 or size <= 0:
            return
        parts = []
        for value in values[:4]:
            hit = re.fullmatch('(\\D*)(\\d+)', str(value))
            if isinstance(value, bool) or not hit:
                return
            parts.append((hit.group(1), int(hit.group(2)), isinstance(value, int)))
        self.store_page_step(parts, tool, arg, size)

    def store_page_step(self, parts, tool, arg, size):
        step = parts[1][1] - parts[0][1]
        even = all((b[1] - a[1] == step for a, b in zip(parts, parts[1:])))
        if step > 0 and even and (len({(lead, whole) for lead, _, whole in parts}) == 1):
            self.page_steps[tool] = (arg, parts[0][0], parts[0][1], step, parts[0][2], size)

    def page_size(self, tool: str) -> int:

        if 0:

            pass
        return self.page_steps[tool][5] if tool in self.page_steps else 0

    def page_value(self, tool: str, index: int) -> tuple[str, Any] | None:

        if 0:

            pass
        got = self.page_steps.get(tool)
        if not got or index < 1 or tool in self.jump_bad:
            return None
        arg, lead, first, step, whole, _ = got
        number = first + (index - 1) * step
        return (arg, number if whole else f'{lead}{number}')

    @_soft(list)
    def rows_by_query(self, tool: str, field: str, query: str) -> list[str]:
        low = ' '.join(query.lower().split())
        out: list[str] = []
        for mark, (name, args) in self.read_args.items():
            if name == tool and isinstance(args.get(field), str) and (' '.join(args[field].lower().split()) == low):
                out += [i for i, _ in self.gather_records(self.read_calls.get(mark))]
        return list(dict.fromkeys(out))

    def call_mark(self, name: str, args: dict[str, Any]) -> str:
        props = (self.schemas.get(name) or {}).get('properties') or {}
        kept: dict[str, Any] = {}
        turn = (self.shapes.get(name) or {}).get('next_arg')
        numbered = (self.page_steps.get(name) or (None, '', 1, 1))[3] == 1
        for key, value in sorted(args.items()):
            first = self.role_pages(props, key, value, name, turn, numbered)
            if isinstance(value, int) and (not isinstance(value, bool)) and first:
                continue
            kept[key] = ' '.join(value.lower().split()) if isinstance(value, str) else value
        return name + _dump(kept)

    def role_pages(self, props, key, value, name, turn, numbered):
        spec = props.get(key) if isinstance(props.get(key), dict) else {}
        first = value in (spec.get('minimum'), spec.get('default')) or (value == 1 and (key == self.page_args.get(name) or (key == turn and numbered)) and (spec.get('minimum') is None) and (spec.get('default') is None))
        return first

    def log_read(self, name: str, args: dict[str, Any], seen: Any) -> None:
        if name in self.page_tools() or name in {self.roles.get(r) for r in ('ask', 'cart', 'cart_view', 'buy', 'refuse')}:
            return
        self.query_is_new(name, args)
        if isinstance(seen, (dict, list)) and (not _failed(seen)):
            self.read_calls[self.call_mark(name, args)] = seen
            self.read_args[self.call_mark(name, args)] = (name, dict(args))
            self.read_at[self.call_mark(name, args)] = (self.version, self.step)

    def cached_page(self, tool: str, args: dict[str, Any]) -> Any:
        mark = self.call_mark(tool, args)
        at = self.read_at.get(mark)
        return self.read_calls.get(mark) if at and at[0] == self.version else None

    def reported_count(self, tool: str, seen: Any) -> int | None:
        shape = self.shapes.get(tool)
        if not shape or not shape.get('count') or (not isinstance(seen, dict)):
            return None
        node = seen if shape['rows'] in seen else next((v for v in seen.values() if isinstance(v, dict) and shape['rows'] in v), seen)
        count = node.get(shape['count'])
        return count if isinstance(count, int) and (not isinstance(count, bool)) and (count >= 0) else None

    def empty_page(self, seen: Any) -> bool:
        if not isinstance(seen, dict) or _failed(seen) or self.gather_records(seen):
            return False
        return not any((isinstance(v, (list, str, dict)) and v or (isinstance(v, (int, float)) and (not isinstance(v, bool)) and (v > 0)) for v in seen.values()))

    def query_is_new(self, name: str, args: dict[str, Any]) -> bool:

        if 0:

            pass
        mark = _dump({k: v for k, v in args.items() if isinstance(v, bool) or not isinstance(v, int)})
        seen = self.page_queries.setdefault(name, set())
        fresh = mark not in seen
        seen.add(mark)
        return fresh

    def page_text(self, ident: str, sx_record: dict[str, Any]) -> str:
        block = _sxfact_block(sx_record) or {}
        rest = {k: v for k, v in sx_record.items() if v is not block and (not isinstance(v, (dict, list)))}
        return f'{ident}: attributes ' + _dump(_clip(block, 120))[:PAGE_ATTR_CHARS] + ' | ' + _dump(_clip(rest, 200))[:PAGE_REST_CHARS]

    def page_read(self, ident: str) -> bool:
        page = self.roles.get('offer')
        if ident in self.opened and (not page or not self.sx_single_target(page) or page in self.views.get(ident, ())):
            return True
        side = self.roles.get('compare')
        return bool(side) and ident in self.opened and (side in self.views.get(ident, ())) and bool(self.sx_shop_note(ident))

class CatalogOpens:

    def _state(self) -> None:
        self._boot_catalogopens = 0
        self.factless: set[tuple[str, str]] = set()
        self.facts_from: dict[str, bool] = {}
        self.compare_ok = 0
        self.compare_bad = 0
        self.bare_pages: dict[str, int] = {}

    def page_tools(self) -> set[str]:

        if 0:

            pass
        page = self.roles.get('offer') or self.roles.get('open')
        return {t for t in (page, self.roles.get('compare')) if t}

    def facts_tool(self) -> str | None:
        sx_known = next((t for t, ok in self.facts_from.items() if ok and self.sx_single_target(t)), None)
        if sx_known:
            return sx_known
        tool = self.roles.get('open')
        return tool if self.facts_from.get(tool or '') is not False and self.sx_single_target(tool) else None

    def compare_facts(self) -> bool | None:

        if 0:

            pass
        return self.facts_from.get(self.roles.get('compare') or '')

    def compare_bare(self) -> bool:

        if 0:

            pass
        seen = self.compare_facts()
        return seen is False or (seen is None and (self.facts_from.get(self.facts_tool() or '') is True or bool(self.roles.get('offer'))))

    def note_facts(self, tool: str, shown: bool) -> None:

        if 0:

            pass
        if shown:
            self.facts_from[tool] = True
        elif self.facts_from.get(tool) is not True:
            self.bare_pages[tool] = self.bare_pages.get(tool, 0) + 1
            if self.bare_pages[tool] >= 2:
                self.facts_from[tool] = False

    def lists_things(self, tool: str) -> bool:
        target = self.sx_single_target(tool) or ''
        return bool(re.search(SHELF_ARG, _snake(target), re.I) or re.search(QUERY_WORDS, _snake(target), re.I)) or tool in self.shapes

    def see(self, tool: str, args: dict[str, Any], view: bool=False, halt: bool=False) -> dict[str, Any] | None:
        reply = self.act(tool, args)
        if reply is None or (halt and self.finished):
            return None
        seen = reply.get('observation')
        self.observe(tool, seen)
        if view:
            self.log_view(tool, seen)
        return reply

    def open_ids(self, tool: str, key: str, ids: Any, view: bool=False, halt: bool=False) -> dict[str, Any] | None:

        if 0:

            pass
        faults: list[str] = []
        args = _shape({key: ids}, self.schemas.get(tool), 'args', faults)
        return None if faults else self.see(tool, args, view, halt)

    def sx_foresee(self, tool: str, key: str, ids: list[str], ready: Any, count: int) -> None:
        actions: list[dict[str, Any]] = []
        for ident in ids:
            if len(actions) >= min(count, self.limits.group_steps, self.left()):
                break
            go = self.env.as_if(len(actions), ready, ident)
            if go is False:
                break
            if go is None:
                continue
            faults: list[str] = []
            args = _shape({key: ident}, self.schemas.get(tool), 'args', faults)
            if faults:
                break
            actions.append({'name': tool, 'args': args})
        self.env.sx_foresee(actions)

    def foresee_pages(self, tool: str, before: dict[str, Any], args: dict[str, Any], seen: Any, may_spend: Any, walked: set[str], pages: int | None) -> None:
        page = self.paging(tool, seen)
        if not page or self.env.kept:
            return
        count, size, key, value = page
        was = before.get(key)
        if isinstance(value, bool) or isinstance(was, bool) or (not isinstance(value, int)) or (not isinstance(was, int)) or (size < 2):
            return
        step = value - was
        if step != size and step != 1:
            return
        self.sx_pages_foreseen(tool, args, walked, value, step, size, count, pages, key, may_spend)

    def sx_pages_foreseen(self, tool, args, walked, value, step, size, count, pages, key, may_spend):
        actions = [{'name': tool, 'args': args}]
        marks = set(walked)
        cap = min(self.limits.group_steps if tool in self.env.proved else self.limits.group_first, self.left())
        while len(actions) < cap:
            value += step
            if not (value < count if step == size else (value - 1) * size < count):
                break
            if pages is not None and len(walked) + len(actions) - 1 > pages:
                break
            faults: list[str] = []
            args = _shape({**args, key: value}, self.schemas.get(tool), 'args', faults)
            mark = self.call_mark(tool, args) if not faults else ''
            if faults or mark in marks or mark in self.read_calls or (not self.env.as_if(len(actions), may_spend, len(actions))):
                break
            marks.add(mark)
            actions.append({'name': tool, 'args': args})
        self.env.sx_foresee(actions)

    def sx_open_each(self, tool: str, key: str, ids: list[str], ready: Any, took: Any, view: bool=False, halt: bool=False, sure: Any=None) -> None:
        for at, ident in enumerate(ids):
            go = ready(ident)
            if go is False:
                break
            if go is None:
                continue
            if sure is not None and (not self.env.kept):
                self.sx_foresee(tool, key, ids[at:], ready, sure())
            reply = self.open_ids(tool, key, ident, view, halt)
            if reply is None:
                break
            took(ident, reply.get('observation'))

    @_part
    def open_fact_pages(self, ids: list[str], keep: int) -> list[str]:
        tool = self.facts_tool()
        target = self.sx_single_target(tool)
        if (not tool or not target) and self.compare_facts() is not True:
            return []
        texts = []
        wanted = [i for i in ids if i in self.rows and i not in self.full and (not self.sold_out(i))]
        unread, wanted = self.compare_batches(wanted, keep, texts)
        if not tool or not target:
            return texts
        return self.open_for_facts(keep, tool, texts, target, unread, wanted)

    def compare_batches(self, wanted, keep, texts):
        side = self.roles.get('compare')
        many = self.compare_target()
        unread: list[str] = []
        while side and many and (self.compare_facts() is True) and (len(wanted) >= 2) and (self.left() > keep) and (not self.finished) and (not self.rushed()):
            room = self.compare_room()
            batch, wanted = (wanted[:room], wanted[room:])
            reply = self.open_ids(side, many, batch, True)
            if reply is None:
                wanted = batch + wanted
                break
            seen = reply.get('observation')
            rows = self.gather_records(seen)
            for ident, sx_record in rows:
                texts.append(f'{ident}: ' + self.show(sx_record)[:1500])
            if rows:
                self.compare_ok = max(self.compare_ok, len(rows))
                unread += [i for i in batch if i not in self.full]
                continue
            self.compare_bad = min(self.compare_bad or 999, len(batch))
            wanted = batch + wanted
            if self.compare_room() >= len(batch):
                break
        return (unread, wanted)

    def open_for_facts(self, keep, tool, texts, target, unread, wanted):

        def ready(ident: str) -> bool | None:

            if 0:

                pass
            if self.left() <= keep or self.finished or self.facts_from.get(tool) is False or self.rushed():
                return False
            return None if (tool, ident) in self.factless else True

        def took(ident: str, seen: Any) -> None:
            if isinstance(seen, dict) and self.ident(seen):
                self.note_facts(tool, bool(_sxfact_block(seen)))
            texts.append(f'{ident}: ' + self.show(seen)[:1500])

        def sure() -> int:

            if 0:

                pass
            return self.limits.group_steps if self.facts_from.get(tool) is True else 2 - self.bare_pages.get(tool, 0)
        self.sx_open_each(tool, target, unread + wanted, ready, took, True, False, sure)
        if texts:
            self.trace.append({'kind': 'open_fact_pages', 'n': len(texts)})
        return texts

    def record_of(self, ident: str) -> str:
        sx_record = self.full.get(ident) or self.rows.get(ident)
        return _dump(_clip(sx_record, 400))[:3000] if sx_record else '(no record seen)'

    def show(self, observation: Any) -> str:
        text = _dump(_clip(observation, SHOW_CHARS if self.gather_records(observation) else TEXT_CHARS))
        if len(text) > OBS_LIMIT:
            text = text[:OBS_LIMIT] + '...(cut)'
        return text

    def compare_target(self) -> str | None:

        if 0:

            pass
        schema = self.schemas.get(self.roles.get('compare') or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _kinds(v)), None)
        if not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def compare_said(self) -> int | None:

        if 0:

            pass
        name = self.roles.get('compare') or ''
        text = next((str(t['function'].get('description') or '') for t in self.tools if t['function']['name'] == name), '')
        found = [int(n) for n in re.findall(COMPARE_SAID, text, re.I) if n]
        return min(found) if found else None

    def compare_room(self) -> int:

        if 0:

            pass
        spec = ((self.schemas.get(self.roles.get('compare') or '') or {}).get('properties') or {}).get(self.compare_target() or '') or {}
        return self.room_under(spec)

    def room_under(self, spec):

        if 0:

            pass
        caps = [spec['maxItems']] if isinstance(spec.get('maxItems'), int) and spec['maxItems'] > 0 else []
        said = self.compare_said()
        if said:
            caps.append(said)
        if self.compare_bad:
            caps.append(max(2, min(self.compare_bad - 1, max(self.compare_ok, 2))))
        return max(1, min(caps)) if caps else max(4, self.compare_ok)

class CatalogNotes:

    def _state(self) -> None:
        self._boot_catalognotes = 0
        self.notes: list[str] = []
        self.note_named = False
        self.sold_lines: set[str] = set()
        self.queued: list[str] = []

    def observe(self, name: str, observation: Any) -> str:
        self.ingest_observation(observation)
        self.tally_order(name, observation)
        lines = self.freeform_lines(observation)
        if not lines:
            return ''
        meaning = self.sx_take_note(lines)
        if meaning:
            self.queued.append(f'(seen on {name}) {meaning}')
        return meaning

    @_part
    def sx_take_note(self, lines: list[str]) -> str:
        self.heard.update(lines)
        prompt = NOTE + '\n\nITEMS AND REQUIREMENTS NOW:\n' + self.sx_ledger() + '\n\nTHE NOTE:\n' + '\n'.join(lines)
        got = self.ask('note', prompt) or {}
        gone = self.sx_mark_gone(got, lines)
        if got.get('kind') not in (None, 'change'):
            return ''
        changed = []
        budget = got.get('budget')
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and (budget > 0) and (budget != self.budget):
            self.budget = budget
            changed.append(f'budget now {budget}')
        drops = self.sx_change_needs(got, lines, changed)
        if gone:
            changed.append('unavailable: ' + ', '.join(gone))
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

    def sx_mark_gone(self, got, lines):
        gone = [str(g) for g in _items(got.get('gone')) if isinstance(g, (str, int))]
        self.unavailable.update((g for g in gone if g in self.rows))
        self.note_sold = bool(gone) or got.get('sold_out') is True
        self.note_named = any((g in self.rows for g in gone))
        if self.note_sold and len(lines) == 1:
            self.sold_lines.update(lines)
        return gone

    def sx_change_needs(self, got, lines, changed):
        added: set[str] = set()
        drops = [e for e in _items(got.get('drop')) if isinstance(e, dict) and str(e.get('need') or '').strip()]
        adds = [e for e in _items(got.get('add')) if isinstance(e, dict) and str(e.get('need') or '').strip()]
        for entry in drops:
            number = self.entry_item(entry)
            item = self.items[number - 1]
            target = str(entry['need']).strip()
            live = [m for m in item.musts + item.told if m not in item.dropped]
            hit = [m for m in live if m == target]
            if not hit:
                hit = [m for m in live if _words(m.split(':')[0]) == _words(target.split(':')[0])][:1]
            named = '' if hit else self.sx_dropped_words(number, target, lines)
            if named:
                changed.append(named)
                continue
            item.dropped.extend(hit or [target])
            changed.append(f'dropped {target}')
        for entry in adds:
            item = self.items[self.entry_item(entry) - 1]
            need = str(entry['need']).strip()
            if need in item.dropped:
                item.dropped = [x for x in item.dropped if x != need]
            if need not in item.musts + item.told:
                item.told.append(need)
            added.add(need)
            changed.append(f'added {need}')
        return drops

    @_soft('')
    @_part
    def sx_dropped_words(self, number: int, target: str, lines: list[str]) -> str:
        item = self.items[number - 1]
        words = item.name.split()
        wishes = [w for w in _items(self.brief.get('wishes')) if isinstance(w, str) and w.strip()]
        if len(words) < 2 and (not wishes):
            return ''
        got = self.ask_dropped(lines, target, number, item, wishes)
        named = {str(w).strip().lower() for w in _items(got.get('name_words')) if isinstance(w, str)}
        out = self.sx_drop_name_words(words, named, number, item, target)
        given = [w for w in wishes if w.strip() in {str(x).strip() for x in _items(got.get('wishes'))}]
        if given:
            self.brief['wishes'] = [w for w in _items(self.brief.get('wishes')) if w not in given]
            self.trace.append({'kind': 'wish_dropped', 'wishes': given, 'note': target[:120]})
            out.append('dropped the wish ' + '; '.join(given))
        return '; '.join(out)

    def ask_dropped(self, lines, target, number, item, wishes):

        if 0:

            pass
        prompt = DROPPED + '\n\nTHE NOTE:\n' + '\n'.join(lines) + f'\n\nWHAT THE NOTE READER TOOK AS GIVEN UP: {target}\nPRODUCT NAME' + (f' (item {number})' if len(self.items) > 1 else '') + f': {item.name}\nWISHES:\n' + ('\n'.join((f'- {w}' for w in wishes)) or '(none)')
        got = self.ask('dropped', prompt) or {}
        return got

    def sx_drop_name_words(self, words, named, number, item, target):
        gone = [w for w in words if w.lower() in named]
        rest = [w for w in words if w.lower() not in named]
        out = []
        if gone and re.search('[a-z0-9]', ' '.join(rest), re.I):
            self.trace.append({'kind': 'name_word_dropped', 'item': number, 'was': item.name, 'words': gone, 'note': target[:120]})
            item.name = ' '.join(rest)
            out.append(f'''"{' '.join(gone)}" no longer holds for ''' + (f'item {number}' if len(self.items) > 1 else 'the item') + f': any {item.name} will do on that point')
        return out

    def sx_evidence(self, observation: Any) -> str:
        ids: list[str] = []

        def walk(node: Any, depth: int) -> None:
            if depth > 6:
                return
            if isinstance(node, dict):
                ident = self.ident(node, False, depth)
                if ident and _sxfact_block(node) and (ident not in ids):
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
        lines = self.sx_evidence_lines(ids, needs)
        if not lines:
            return ''
        return "[evidence: keys whose names contain a requirement's property; one naming a different property (another part or aspect) decides nothing, and a key with another name may still hold the same property] " + ' | '.join(lines)

    def sx_evidence_lines(self, ids, needs):
        many = len(self.items) > 1
        lines = []
        for ident in ids[:12]:
            block = _sxfact_block(self.full.get(ident) or {}) or {}
            parts = []
            for number, need in needs[:8]:
                prop = need.split(':', 1)[0].strip()
                hits = [f'{k}={str(v)[:80]}' for k, v in block.items() if _names(_stem(prop), _stem(k))]
                tag = f'(item {number}) ' if many else ''
                if hits:
                    parts.append(f'{tag}{prop} -> ' + ', '.join(hits[:3]))
                elif self.sx_title_value(ident, block, number, need):
                    parts.append(f"{tag}{prop} -> title states '{need.split(':', 1)[1].strip()}'")
            if parts:
                lines.append(f'{ident}: ' + '; '.join(parts))
        return lines

    def sx_title_value(self, ident: str, block: dict[str, Any], number: int, need: str) -> bool:
        prop, _, value = need.partition(':')
        own = self.item_number(ident)
        if not block or not prop.strip() or (own and own != number) or (need in {n for _, n in self.refs}) or (need in self.ref_values):
            return False
        if re.search(OPEN_NOT, value, re.I) or re.search('(?<![a-z])\\d', value.lower()) or (not 0 < len(re.findall('[a-z0-9]+', value.lower())) <= 3):
            return False
        if any((_names(_stem(prop), _stem(k)) or _names(_spelled(prop), _spelled(k)) for k in block)):
            return False
        return self.stated_in_title(ident, value)

    def stated_in_title(self, ident, value):

        if 0:

            pass
        key = self.title_key()
        title = (self.full.get(ident) or {}).get(key) or (self.rows.get(ident) or {}).get(key) if key else None
        return isinstance(title, str) and _title_states(title, value)

class Catalog(CatalogRows, CatalogPages, CatalogOpens, CatalogNotes):

    def _state(self) -> None:
        self._boot_catalog = 0
        CatalogRows._state(self)
        CatalogPages._state(self)
        CatalogOpens._state(self)
        CatalogNotes._state(self)

class SearchStore:

    def _state(self) -> None:
        self._boot_searchstore = 0
        self.code_tries: list[bool] = []
        self.codes_dead = False
        self.early_lined = False
        self.store_mode: str | None = None
        self.order_up = 0
        self.order_down = 0
        self.mode_probes = 0
        self.stated_read: set[int] = set()
        self.told: set[str] = set()
        self.handed = 0
        self.probe: tuple[str, str] | None = None

    @staticmethod
    def id_spot(ident: str) -> float | None:
        if 0:
            pass
        tail = re.search('([0-9a-f]{6,})$', str(ident or ''))
        return int(tail.group(1), 16) / 16 ** len(tail.group(1)) if tail else None

    def store_reach(self, name: str, seen: Any) -> int:

        if 0:

            pass
        page = self.paging(name, seen)
        if not page:
            return 0
        _count, shown, param, value = page
        return self.page_reach(name, param, value, shown)

    def page_reach(self, name, param, value, shown):

        if 0:

            pass
        spec = ((self.schemas.get(name) or {}).get('properties') or {}).get(param) or {}
        top = spec.get('maximum') if isinstance(spec, dict) else None
        if not isinstance(top, int) or isinstance(top, bool) or (not isinstance(value, int)) or isinstance(value, bool) or (shown <= 0):
            return 0
        if value == 2 and shown != 2:
            return top * shown
        if value == shown:
            return top + shown
        return 0

    def tally_order(self, name: str, seen: Any) -> None:

        if 0:

            pass
        if name != (self.roles.get('search') or '') or self.store_mode == 'single':
            return
        return self.count_page_order(seen, name)

    def count_page_order(self, seen, name):
        ids = [i for i, _ in self.gather_records(seen)]
        count = self.reported_count(name, seen)
        if len(ids) < 3 or count is None or count < 4 * len(ids):
            return
        if self.flat_page(ids, count):
            self.order_up += 1
            self.order_reach = self.store_reach(name, seen) or self.order_reach
        elif ids != sorted(ids):
            self.order_down += 1

    def id_ordered(self) -> bool:

        if 0:

            pass
        return self.store_mode == 'ladder' and self.order_up >= 1 and (self.order_down == 0)

    def flat_page(self, ids: list[str], count: int | None) -> bool | None:

        if 0:

            pass
        if count is None or len(ids) < 3 or count < 4 * len(ids):
            return None
        spots = [self.id_spot(i) for i in ids]
        if any((spot is None for spot in spots)):
            return None
        return ids == sorted(ids) and max(spots) < 3 * len(ids) / count

    def single_words(self, number: int, extra: list[str] | tuple[str, ...]=()) -> list[str]:
        item = self.items[number - 1]
        own = {w.lower() for w in re.findall('[A-Za-z0-9]+', (item.shelf or '') + ' ' + item.name)}
        words = [w for value in list(extra) + [value for value, _ in self.sx_value_words(number)] for w in _value_tokens(value)]
        return self.findable_words(words, own)

    def findable_words(self, words, own):

        if 0:

            pass
        return [w for w in dict.fromkeys(words) if (len(w) >= 3 or (len(w) == 2 and (not w.isdigit()))) and w.lower() not in own and (w.lower() not in self.dead_codes) and (not re.fullmatch(JOINERS, w, re.I))]

    @_soft(None)
    @_part
    def judge_store(self, name: str, args: dict[str, Any], seen: Any) -> None:
        if self.store_mode is not None or self.mode_probes >= self.limits.mode_probes or self.finished:
            return
        plan = self.value_template()
        if not plan or plan[0] != name or (not isinstance(args, dict)):
            return
        tool, base, field = plan
        text = args.get(field)
        if not isinstance(text, str) or len(text.split()) < 2:
            return
        ids = [i for i, _ in self.gather_records(seen)]
        if len(ids) < 3:
            return
        self.parse_shape(name, seen)
        turn = (self.shapes.get(name) or {}).get('next_arg')
        extra = {k: v for k, v in args.items() if k != field and k not in base}
        if turn in extra or any((isinstance(v, (dict, list)) for v in extra.values())):
            return
        count = self.reported_count(name, seen)
        if ids != sorted(ids) or self.flat_page(ids, count) is False:
            return
        word = self.probe_word(text, seen)
        if not word or self.left() <= self.tail() + self.limits.mode_keep:
            return
        faults: list[str] = []
        call = _shape({**base, **extra, field: word}, self.schemas.get(tool), 'args', faults)
        if faults:
            return
        self.mode_probes += 1
        fresh = False
        alone = self.cached_page(tool, call)
        if alone is None:
            reply = self.act(tool, call)
            if reply is None:
                return
            alone = reply.get('observation')
            fresh = True
        own_count, why = self.mode_verdict(alone, tool, count, ids)
        if fresh and self.store_mode == 'single':
            self.observe(tool, alone)
            self.probe = (self.call_mark(tool, call), f"[Aura searched {_dump(word)} alone to measure this store's search (one step); it showed]\n" + self.show(alone))
        self.trace.append({'kind': 'store_mode', 'mode': self.store_mode, 'why': why or 'the word alone showed nothing', 'query': text, 'word': word, 'count': count, 'word_count': own_count})

    def probe_word(self, text, seen):
        sx_known = {w.lower() for number in range(1, len(self.items) + 1) for w in self.single_words(number)}
        word = next((w for w in text.split()[:MODE_LEAD] if w.lower() in sx_known), None)
        word = (self.rare_word(text, sx_known, seen) if not self.mode_probes else None) or word
        return word

    def mode_verdict(self, alone, tool, count, ids):
        own = [i for i, _ in self.gather_records(alone)]
        self.parse_shape(tool, alone)
        own_count = self.reported_count(tool, alone)
        why = ''
        if count is not None and own_count is not None and (count < own_count):
            self.store_mode, why = ('ladder', 'a word added: fewer rows')
        elif count is not None and own_count is not None and (count > own_count):
            self.store_mode, why = ('single', 'more words count more rows: any word matches')
        elif own:
            at = min(len(own), len(ids))
            lower = ids[at - 1] < sorted(own)[at - 1]
            if lower:
                self.store_mode, why = ('single', 'more words list more rows, in id order, unranked')
            else:
                why = "the longer query's rows are the word's own rows or sit higher: nothing shown either way"
        return (own_count, why)

    def rare_word(self, text: str, sx_known: set[str], seen: Any) -> str | None:
        words = [w for w in dict.fromkeys(text.split()) if w.lower() in sx_known]
        texts = [_text_words(_dump(sx_record)) for _, sx_record in self.gather_records(seen)]
        held = {w: sum((1 for have in texts if set(_value_tokens(w)) <= have)) for w in words if _value_tokens(w)}
        return self.rarest_held(held, words, text, texts)

    def rarest_held(self, held, words, text, texts):

        if 0:

            pass
        rare = sorted((w for w in held if held[w] >= 1), key=lambda w: (held[w], words.index(w)))
        if not rare:
            return None
        self.trace.append({'kind': 'store_probe', 'query': text, 'word': rare[0], 'rows': held[rare[0]], 'of': len(texts), 'words': held})
        return rare[0]

    def words_ahead(self, tool: str, base: dict[str, Any], field: str, words: list[str], stop_at: int) -> list[dict[str, Any]]:
        actions: list[dict[str, Any]] = []
        for word in words:
            faults: list[str] = []
            args = _shape({**base, field: word}, self.schemas.get(tool), 'args', faults)
            if faults or len(actions) >= self.limits.group_steps or self.step + len(actions) >= stop_at or (self.cached_page(tool, args) is not None):
                break
            actions.append({'name': tool, 'args': args})
        return actions

    @_part
    def single_moves(self, number: int, tool: str, base: dict[str, Any], field: str, stop_at: int, extra: list[str]) -> list[str]:
        shown: list[str] = []
        read: list[tuple[int, dict[str, Any], Any]] = []
        words = self.single_words(number, extra)[:self.limits.single_words]
        for at, word in enumerate(words):
            faults: list[str] = []
            args = _shape({**base, field: word}, self.schemas.get(tool), 'args', faults)
            if faults or self.finished or self.step >= stop_at:
                break
            seen = self.cached_page(tool, args)
            if seen is None:
                if not self.env.kept:
                    self.env.sx_foresee(self.words_ahead(tool, base, field, words[at:], stop_at))
                reply = self.see(tool, args)
                if reply is None:
                    return shown
                seen = reply.get('observation')
            self.told.add(self.call_mark(tool, args))
            if self.gather_records(seen):
                self.parse_shape(tool, seen)
                count = self.reported_count(tool, seen)
                read.append((count if count is not None else 10 ** 9, args, seen))
                shown.append(f'{word}: ' + self.show(seen))
            else:
                shown.append(f'{word}: no rows')
        deep = []
        for count, args, seen in sorted(read, key=lambda entry: entry[0]):
            size = len(self.gather_records(seen))
            if size and count == 10 ** 9:
                deep.append((count, args, seen, self.limits.single_pages))
            elif size and count <= max(self.limits.single_fill * size, self.limits.single_rows):
                deep.append((count, args, seen, -(-count // size)))
        for count, args, seen, pages in deep[:self.limits.single_deep]:
            self.read_to_end(seen, tool, args, stop_at, pages, shown, field)
        if self.brief.get('pick') not in ('cheapest', 'most', 'least'):
            done = {self.call_mark(tool, args) for _, args, _, _ in deep[:self.limits.single_deep]}
            for _, args, seen in sorted(read, key=lambda entry: entry[0]):
                if self.call_mark(tool, args) in done or self.finished or self.step >= stop_at:
                    continue
                wanting = self.fit_wanting()
                if not wanting:
                    break
                self.deepen_result(tool, args, seen, wanting, stop_at, shown, field)
        return shown

    def read_to_end(self, seen, tool, args, stop_at, pages, shown, field):
        start = self.step
        had = len(self.seen_order)
        cap = max(self.limits.single_pages, -(-self.limits.single_rows // max(1, len(self.gather_records(seen)))))
        self.sx_read_on(tool, args, seen, lambda n: self.step < stop_at, min(cap, pages) - 1)
        if self.step > start:
            shown.append(f'Aura read {self.step - start} more page(s) of {_dump(args.get(field))} (the fewest matches): ' + (self.sx_hand_over(self.seen_order[had:]) or 'no row new to Aura') + '.')

    def deepen_result(self, tool, args, seen, wanting, stop_at, shown, field):
        had = len(self.seen_order)
        got = self.deep_on(tool, args, seen, 'single', wanting, stop_at=stop_at)
        which = ', '.join((str(n) for n in wanting))
        if got:
            shown.append(f'Aura read {len(got)} more page(s) of {_dump(args.get(field))} (no listing shown yet meets the stated rules of item(s) {which}): ' + (self.sx_hand_over(self.seen_order[had:]) or 'no row new to Aura') + '.')

    def rows_short(self, ids: list[str]) -> tuple[list[str], int]:
        cat_key = self.sx_category_key()
        mine = [i for i in dict.fromkeys(ids) if i in self.rows and (not cat_key or self.item_number(i))]
        lines: list[str] = []
        for ident in mine:
            line = _dump(_clip(self.rows[ident], HAND_TEXT))
            if self.handed + len(line) + 1 > self.limits.hand_chars:
                break
            lines.append(line)
            self.handed += len(line) + 1
        return (lines, len(set(ids)) - len(mine))

    def sx_hand_over(self, ids: list[str]) -> str:
        if not ids:
            return ''
        lines, other = self.rows_short(ids)
        many = len(set(ids))
        left = many - other - len(lines)
        self.trace.append({'kind': 'handed', 'rows': many, 'shown': len(lines), 'other': other, 'left': left})
        said = f'{many} rows new to Aura, {many - other} of them in a category asked for'
        if lines:
            said += (f' (the first {len(lines)} shown)' if left else '') + ':\n' + '\n'.join(lines)
        return said

    def held_pages(self, tool: str, args: dict[str, Any], seen: Any) -> str:
        if tool not in self.shapes:
            return ''
        ids, pages = self.pages_walked(tool, args, seen)
        return self.sx_say_held(pages, ids)

    def pages_walked(self, tool, args, seen):
        walked = {self.call_mark(tool, args)}
        ids: list[str] = []
        pages = 0
        while True:
            args = self.next_page(tool, args, seen) or {}
            mark = self.call_mark(tool, args) if args else ''
            if not args or mark in walked or mark not in self.read_calls or (self.read_at.get(mark, (None, 0))[0] != self.version):
                break
            walked.add(mark)
            seen = self.read_calls[mark]
            pages += 1
            ids += [i for i, _ in self.gather_records(seen)]
        return (ids, pages)

    def sx_say_held(self, pages, ids):
        if not pages:
            return ''
        lines, other = self.rows_short(ids)
        many = len(set(ids))
        left = many - other - len(lines)
        self.trace.append({'kind': 'handed', 'rows': many, 'shown': len(lines), 'other': other, 'left': left, 'pages': pages})
        said = f'\n[Aura] Aura has also read the next {pages} page(s) of this search: {many} rows, {many - other} of them in a category asked for'
        if lines:
            said += (f' (the first {len(lines)} shown)' if left else '') + ':\n' + '\n'.join(lines)
        return said + ('' if lines else '.')

    def take_probe(self) -> str:

        if 0:

            pass
        probe, self.probe = (self.probe, None)
        if probe is None or probe[0] in self.told:
            return ''
        self.told.add(probe[0])
        return probe[1]

    @_part
    def single_stated(self) -> str:
        plan = self.value_template()
        if self.store_mode != 'single' or not plan or self.finished or self.rushed():
            return ''
        todo = [n for n in range(1, len(self.items) + 1) if n not in self.stated_read]
        if not todo:
            return ''
        tool, base, field = plan
        keep = self.tail() + self.msgs_free() + self.limits.scan_keep // 2
        stop_at = min(self.step + self.limits.stated_steps, self.step + self.left() - keep)
        shown: list[str] = []
        start = self.step
        for number in todo:
            if self.step >= stop_at or self.finished:
                break
            self.stated_read.add(number)
            item = self.items[number - 1]
            wanted = self.stated_wanted(item)
            if not self.single_words(number, wanted):
                continue
            room = max(0, stop_at - self.step)
            keep_open = min(self.limits.single_opens, max(0, room - 2))
            shown += self.single_moves(number, tool, base, field, stop_at - keep_open, wanted)
            self.open_ranked(number, stop_at, shown)
        if not shown:
            return ''
        self.trace.append({'kind': 'single_stated', 'items': todo, 'steps': self.step - start})
        return "\n[Aura searched each item's stated values one word at a time (this store lists every word's rows), read the result with the fewest matches to its end and opened the rows more of the words found]\n" + '\n'.join(shown)

    def stated_wanted(self, item):

        if 0:

            pass
        wanted = [m.split(':', 1)[1].strip() for m in item.musts if ':' in m and m not in [need for _, need in self.refs]]
        wanted = [w for w in wanted if w and len(w.split()) <= 3 and (not re.search(OPEN_NOT, w, re.I)) and (w.lower() not in self.dead_codes)]
        return wanted

    def open_ranked(self, number, stop_at, shown):
        rows = self.single_ranked(number)
        if rows and self.step < stop_at:
            opened = self.open_fact_pages([i for i in rows if i not in self.full][:min(self.limits.single_opens, stop_at - self.step)], self.tail() + self.limits.value_keep)
            if opened:
                shown.append('opened: ' + ' | '.join(opened)[:2400])

    def single_ranked(self, number: int) -> list[str]:
        item = self.items[number - 1]
        cat_key = self.sx_category_key()
        hits = self.value_hits()
        rows = self.sx_rows_in_budget(hits, cat_key, item)
        cheapest = self.brief.get('pick') == 'cheapest'
        rows.sort(key=lambda i: (-hits[i], self.price_rank(i) if cheapest else 0))
        return self.open_order(rows, number)

    def sx_rows_in_budget(self, hits, cat_key, item):
        cap = self.budget if isinstance(self.budget, (int, float)) else None
        prices = [self.price_of(i) for i in hits]
        if cap is not None and prices and all((p is not None and p > 10 * cap for p in prices)):
            cap = None
        rows = [i for i in hits if self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))) and (cap is None or (self.price_of(i) or 0) <= cap)]
        return rows

    def single_values(self, number: int, tool: str, base: dict[str, Any], field: str, fresh: list[str], budget: int, seen: list[str]) -> int:
        start = self.step
        keep = min(self.limits.single_opens, max(0, budget - 2))
        self.single_moves(number, tool, base, field, self.step + budget - keep, fresh)
        spent = self.step - start
        item = self.items[number - 1]
        rows = self.single_ranked(number)
        words = [w for w in self.single_words(number, fresh)[:self.limits.single_words]]
        seen.append(f"item {number} ({item.name}), each value word alone ({', '.join(words)}): " + (', '.join(rows[:6]) or 'no row of that kind'))
        room = min(self.limits.single_opens, budget - spent)
        if rows and room > 0:
            opened = self.open_fact_pages([i for i in rows if i not in self.full][:room], self.tail() + self.limits.value_keep)
            spent += len(opened)
            if opened:
                seen.append('opened: ' + ' | '.join(opened)[:2400])
        self.trace.append({'kind': 'single_values', 'item': number, 'words': words, 'rows': rows[:6], 'steps': spent})
        return spent

class SearchDepth:

    def _state(self) -> None:
        self._boot_searchdepth = 0
        self.deep_read = 0
        self.deep_more = 0
        self.pages_read = 0
        self.paged_obs: list[Any] = []
        self.order_reach = 0
        self.decline_holds = 0
        self.decline_filled = False
        self.refusal_repaired = False
        self.hits_opened = False
        self.cart_judged_hold = False
        self.judged_filled = False

    def deep_room(self, capped: bool=True, keep: int=0) -> int:
        if self.finished or self.rushed():
            return 0
        room = self.left() - self.closing_keep() - self.limits.item_reserve * len(self.unheld_items()) - keep
        return max(0, min(room, self.limits.deep_pages - self.deep_read) if capped else room)

    def category_read(self, number: int) -> tuple[int, int | None, bool]:

        if 0:

            pass
        item = self.items[number - 1]
        own = _roots(item.name) | _roots(item.shelf or '')
        have = self.rows_of_item(number)
        closed, size = self.category_size(number, own)
        return (have, size, closed or (size is not None and have >= size))

    def category_size(self, number, own):
        sizes: list[int] = []
        closed = False
        plan = self.value_template()
        lists = {plan[0] if plan else None, self.roles.get('search')} - {None}
        for mark, (tool, _) in list(self.read_args.items()):
            if tool in lists and tool not in self.shapes:
                self.parse_shape(tool, self.read_calls.get(mark))
        for cover in self.sx_coverage():
            if number not in cover.items or cover.count is None or cover.count <= 0 or (cover.cap is not None):
                continue
            props = (self.schemas.get(cover.tool) or {}).get('properties') or {}
            text = ' '.join((v for k, v in cover.args.items() if isinstance(v, str) and 'enum' not in (props.get(k) or {})))
            if not _roots(text) <= own:
                continue
            sizes.append(cover.count)
            closed = closed or cover.whole()
        size = max(sizes) if sizes else None
        return (closed, size)

    @_soft('')
    def run_cart(self, lines: dict[str, int], drop: list[str], keep: int) -> bool:
        cart = self.roles.get('cart') or ''
        calls = self.sx_cart_calls(lines, drop) if cart else None
        if calls is None or len(calls) + keep > self.left():
            return False
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            reply = None if faults else self.act(cart, args)
            if reply is None:
                return False
            self.sx_note_cart(cart, args, reply.get('observation'))
            if self.finished:
                return False
        return True

    def repair_plan(self, held: dict[str, int], keep_held: bool) -> dict[str, int]:
        plan: dict[str, int] = {}
        for number, item in enumerate(self.items, 1):
            mine = [i for i in held if self.item_number(i) == number] if keep_held else []
            pick = next((i for i in mine if self.buyable(i) and i in self.full and (self.price_of(i) is not None) and self.clause_needs(i, number)), None)
            needs = [need for owner, need in self.needs_now() if owner == number]
            # Without stated needs, do not invent a cheaper search-rank alt (often a near-miss).
            alt = self.clause_fit(number, plan) if needs else None
            if pick and alt and (self.brief.get('pick') == 'cheapest') and ((self.price_of(alt) or 0.0) < (self.price_of(pick) or 0.0)):
                pick = alt
            pick = pick or alt
            if not pick:
                return {}
            plan[pick] = item.qty
        return plan

    def judged_repair_plan(self, held: dict[str, int]) -> dict[str, int]:
        """sasu6 C1: after a refused checkout with no all-proven plan: keep each held line that is in stock, priced and
        not contradicted, fill at most one open item from opened candidates, and order only what the independent
        judge passes inside the budget; otherwise nothing (the decline path stays as it was)."""
        if self.finished or self.rushed() or self.no_credit or (self.left() <= self.closing_keep() + 2) or (not self.judges(self.limits.spend_hard)):
            return {}
        plan: dict[str, int] = {}
        open_items: list[int] = []
        for number, item in enumerate(self.items, 1):
            needs = [need for owner, need in self.needs_now() if owner == number]
            alt = self.clause_fit(number, plan) if needs else None
            mine = next((i for i in held if self.item_number(i) == number and i in self.full and self.buyable(i) and (self.price_of(i) is not None) and (self.unstated_need(i, number) is None) and (self.phrase_fit(i, number) is not False)), None)
            if mine and alt and (self.brief.get('pick') == 'cheapest') and ((self.price_of(alt) or 0.0) < (self.price_of(mine) or 0.0)):
                mine = alt
            pick = mine or alt
            if pick:
                plan[pick] = item.qty
            else:
                open_items.append(number)
        if len(open_items) > 1:
            return {}
        pool: list[Any] = [None]
        if open_items:
            number = open_items[0]
            needs = [need for owner, need in self.needs_now() if owner == number]
            if not needs:
                return {}
            pool = [i for i in self.ranked_candidates(number) if i not in plan and self.unstated_need(i, number) is None and (self.phrase_fit(i, number) is not False)]
        for extra in pool[:self.limits.judged_fill_tries]:
            trial = dict(plan)
            if extra is not None:
                trial[extra] = self.items[open_items[0] - 1].qty
            if not self.sx_plan_affordable(trial) or self.left() <= self.closing_keep() + 2:
                continue
            if self.judged_ok(list(trial), True):
                self.trace.append({'kind': 'refusal_repair_judged', 'plan': list(trial)})
                return trial
        return {}

    @_soft('')
    def refusal_repair(self) -> str:
        if self.refusal_repaired or self.finished or self.refused_at < 0 or (not self.roles.get('cart')) or (not self.roles.get('buy')) or self.bound:
            return ''
        if self.clock() >= self.limits.last_turn - self.limits.time_margin or self.left() <= self.closing_keep() + 2:
            return ''
        self.refusal_repaired = True
        self.know_prices()
        held = {i: self.sx_held_units(i) or 0 for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0}
        plan = self.repair_plan(held, True)
        if not plan or not self.sx_plan_affordable(plan):
            plan = self.repair_plan(held, False)
        checked = False
        if not plan or not self.sx_plan_affordable(plan):
            plan = self.judged_repair_plan(held)
            checked = bool(plan)
        if not plan or not self.sx_plan_affordable(plan):
            self.trace.append({'kind': 'refusal_repair', 'plan': None, 'held': list(held)})
            return ''
        same = set(plan) == set(held) and all((held[i] == plan[i] for i in plan))
        if not same and (not self.run_cart(plan, [i for i in held if i not in plan], self.tail() + 1)):
            self.trace.append({'kind': 'refusal_repair', 'plan': list(plan), 'held': list(held), 'set': False})
            return ''
        self.trace.append({'kind': 'refusal_repair', 'plan': list(plan), 'held': list(held), 'same': same})
        lead = 'After the refused checkout Aura re-read the cart against the prices, stock, budget and requirements now in force'
        how = 'and the cart still meets each requirement' if same else 'and replaced the lines that no longer did with the cheapest opened listings whose records state every requirement, in stock and inside the budget'
        how = how if not checked else 'and an independent check of the opened records says this cart meets every requirement now in force, in stock and inside the budget'
        return f'{lead}, {how}, so "nothing fits" is not shown. Cart now: {self.cart_text()}. Check out with a call on its own; end without buying only if a record clearly breaks a requirement.'

    @_soft('')
    def refused_again(self) -> str:
        """sasu7 R1 (G2, L4): the checkout is sent again with the very cart the store refused. Once per refusal, code
        re-reads that cart's accounts: a line no longer buyable or a cart over the budget now in force goes to the
        refusal repair (proven plan, then judged plan); under a cheapest rule, opened in-stock listings whose records
        state every requirement and cost less than a cart line are checked and swapped in, or shown. Nothing found:
        the checkout goes on unchanged (a same-cart checkout often passes)."""
        if self.finished or self.refused_at < 0 or self.again_at == self.refused_at or (not self.refused_cart) or (not self.roles.get('cart')):
            return ''
        held = {i: self.sx_held_units(i) or 0 for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0}
        if held != self.refused_cart or self.left() <= self.closing_keep() + 2 or self.clock() >= self.limits.last_turn - self.limits.time_margin:
            return ''
        self.again_at = self.refused_at
        each = self.brief.get('budget_scope') == 'each'
        capped = isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool))
        costs = [(self.price_of(i) or 0.0) * (1 if each else units) for i, units in held.items()]
        over = capped and (any((c > self.budget + 1e-09 for c in costs)) if each else sum(costs) > self.budget + 1e-09)
        lost = [i for i in held if not self.buyable(i)]
        self.trace.append({'kind': 'refused_again', 'held': list(held), 'over': over, 'lost': lost})
        if over or lost:
            repair = self.refusal_repair()
            if repair:
                return 'Not run yet (no step used). ' + repair
            last = self.trace[-1] if self.trace and isinstance(self.trace[-1], dict) else {}
            if last.get('kind') == 'refusal_repair' and last.get('plan') is None:
                self.refusal_repaired = False
            why = '; '.join(([f"{', '.join(lost)} is no longer in stock"] if lost else []) + ([f'the cart costs more than the budget of {self.budget:g} now in force'] if over else []))
            return f'Not run yet (no step used). The store refused this same cart and it has not changed since: {why}. Replace that line with an in-stock listing whose record meets every requirement, inside the budget, then check out.\nCart now: ' + self.cart_text()
        if self.bound:
            return ''
        if self.unsatisfied_refs({need for _, need in self.needs_now()}):
            return ''
        before = self.step
        cheaper = self.sx_late_fit(True)
        if cheaper and self.step != before and (not self.finished):
            return 'Not run yet (your checkout call). The store refused this same cart, so Aura acted on it:' + cheaper + '\nCart now: ' + self.cart_text()
        if not cheaper or self.finished:
            return cheaper.strip()
        return 'Not run yet (no step used). The store refused this same cart and it has not changed since.' + cheaper + '\nCart now: ' + self.cart_text()

    def decline_guard(self) -> str:
        if self.finished:
            return ''
        repair = self.refusal_repair()
        if repair:
            return repair
        low = self.left() <= self.closing_keep() + self.limits.decline_keep
        numbers = self.unheld_items() or list(range(1, len(self.items) + 1))
        state = {number: self.category_read(number) for number in numbers}
        shut = any((closed for _, _, closed in state.values()))
        said = self.read_said(state)
        if not low and (not shut) and (self.decline_holds < self.limits.decline_holds) and self.can_search_on():
            self.decline_holds += 1
            self.trace.append({'kind': 'decline_held', 'hold': self.decline_holds, 'read': {n: [have, size] for n, (have, size, _) in state.items()}})
            how = 'one rare word at a time (a required value, a brand or shop seen on the rows), each result read to its end' if self.store_mode == 'single' else "the item's name alone, page after page, and its name with one more word seen on its rows (a brand, a shop, a value)"
            return f'Ending without a purchase says the store has no listing that fits, and that is shown only when the whole category of an item was read. {said}. The unread part may hold the fit: read on with {how}, open what may fit and buy it. An ending that is not shown earns nothing.'
        if (low or shut) and self.cart_ids() and (not self.cart_stated()):
            return self.judged_cart_hold()
        return self.fill_at_decline(low, shut, said)

    def sx_plan_affordable(self, lines: dict[str, int]) -> bool:
        if not lines or not self.know_prices():
            return False
        each = self.brief.get('budget_scope') == 'each'
        capped = isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool))
        spend = 0.0
        for ident, units in lines.items():
            price = self.price_of(ident)
            if price is None or ident not in self.full or (not self.buyable(ident)) or ((units or 0) <= 0):
                return False
            cost = price * (1 if each else units)
            if capped and each and (cost > self.budget + 1e-09):
                return False
            spend += cost
        return each or not capped or spend <= self.budget + 1e-09

    def judged_ok(self, ids: list[str], lead: bool) -> bool:

        if 0:

            pass
        self.check_cart(ids if lead else None, self.limits.spend_hard)
        return self.verdicts.get(self.check_key(ids if lead else self.cart_ids())) is True

    @_soft('')
    def judged_cart_hold(self) -> str:
        if self.cart_judged_hold or self.finished or (not self.roles.get('buy')):
            return ''
        self.cart_judged_hold = True
        ids = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        lines = {i: self.sx_held_units(i) or 0 for i in ids}
        if not ids or self.missing_items() or (not self.sx_plan_affordable(lines)) or (self.left() <= self.closing_keep() + 1):
            return ''
        ok = self.judged_ok(ids, False)
        self.trace.append({'kind': 'decline_cart_judged', 'lines': ids, 'ok': ok})
        if not ok:
            return ''
        return f"An independent check of the records of the cart's listings says they meet every requirement in force, and the cart is in stock and inside the budget. Ending without a purchase earns nothing here: check out with a call on its own. End without buying only if a record clearly breaks a requirement. Cart now: {self.cart_text()}."

    def ranked_candidates(self, number: int) -> list[str]:
        forbidden = []
        for owner, need in self.needs_now():
            if owner == number:
                prop, _, value = need.partition(':')
                if prop.strip() and value.strip():
                    forbidden.append((prop, value))
        pool = [i for i in self.named_ids(number) if i in self.full and self.buyable(i) and (self.price_of(i) is not None) and (not any((self.clause_value(i, prop, value) is False for prop, value in forbidden)))]
        return sorted(dict.fromkeys(pool), key=lambda i: self.price_of(i) or 0.0)

    @_soft('')
    def judged_fill(self) -> str:
        if self.judged_filled or self.finished or len(self.items) != 1 or self.cart_ids() or self.cart_lines or self.bound or (not self.roles.get('cart')) or (not self.know_prices()):
            return ''
        self.judged_filled = True
        qty = self.items[0].qty
        tried = []
        for ident in self.ranked_candidates(1)[:self.limits.judged_fill_tries]:
            if not self.sx_plan_affordable({ident: qty}) or self.left() <= self.closing_keep() + 2 or (not self.judges(self.limits.spend_hard)):
                continue
            tried.append(ident)
            if self.judged_ok([ident], True):
                if not self.set_cart({ident: qty}, 2):
                    break
                self.trace.append({'kind': 'decline_judged_fill', 'line': ident, 'tried': tried})
                return f'An independent check of the opened records says {ident} meets every requirement in force, and it is the cheapest such listing read, in stock and inside the budget, so "nothing fits" is not shown. Aura put it in the cart. Cart now: {self.cart_text()}. Check out with a call on its own; end without buying only if its record clearly breaks a requirement.'
        self.trace.append({'kind': 'decline_judged_fill', 'line': None, 'tried': tried})
        return ''

    @_soft('')
    def open_hits(self, numbers: list[int]) -> str:
        if self.hits_opened or self.finished or self.store_mode != 'single':
            return ''
        hits = self.value_hits()
        keep = len(self.sx_cart_calls({f'#{n}': 1 for n in numbers}, []) or numbers) + self.tail()
        rows = [i for i, n in sorted(hits.items(), key=lambda e: (-e[1], self.price_rank(e[0]))) if n >= 2 and i in self.rows and (i not in self.full) and self.buyable(i) and (self.item_number(i) in numbers)]
        if not rows or self.left() <= keep:
            return ''
        self.hits_opened = True
        texts = self.open_fact_pages(rows[:self.limits.hit_opens], keep)
        self.trace.append({'kind': 'hits_opened', 'rows': rows[:6], 'read': len(texts)})
        if not texts:
            return ''
        return 'Aura first opened listings that the store lists under several of the required values; buy the one that meets every requirement, and end only if none does:\n' + '\n'.join(texts)

    def read_said(self, state):

        if 0:

            pass
        said = '; '.join(((f'item {n} ({self.items[n - 1].name})' if len(self.items) > 1 else self.items[n - 1].name) + f': {have} rows of its category read' + (f' of {size} that a search of its name counts' if size is not None else ', and no search of its name alone has shown how many there are') for n, (have, size, _) in state.items()))
        return said

    def fill_at_decline(self, low, shut, said):
        if self.decline_filled:
            return ''
        self.decline_filled = True
        filled = self.fill_short_cart() if self.cart_ids() else self.restore_empty_cart()
        self.trace.append({'kind': 'decline_filled', 'filled': bool(filled), 'lines': self.cart_ids()})
        if not filled:
            return self.judged_fill()
        why = 'A listing that Aura opened states every requirement' if low or shut else f'No category was read to its end ({said})'
        self.trace.append({'kind': 'decline_fill_late', 'low': low, 'shut': shut}) if low or shut else None
        return f'{why}, so "nothing fits" is not shown. Aura put in the cart, for each item, the cheapest opened listing whose record states every requirement. Cart now: {self.cart_text()}. Check out with a call on its own.'

    def cart_stated(self) -> bool:
        lines = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        if not lines or not self.know_prices():
            return False
        each = self.brief.get('budget_scope') == 'each'
        return self.lines_stated(lines, each)

    def lines_stated(self, lines, each):
        spend = 0.0
        for ident in lines:
            price = self.price_of(ident)
            if price is None or ident not in self.full or (not self.buyable(ident)):
                return False
            if not any((ident in self.named_ids(n) and self.clause_needs(ident, n) for n in range(1, len(self.items) + 1))):
                return False
            cost = price * (1 if each else self.sx_held_units(ident) or 0)
            if each and isinstance(self.budget, (int, float)) and (cost > self.budget + 1e-09):
                return False
            spend += cost
        return each or not isinstance(self.budget, (int, float)) or spend <= self.budget + 1e-09

    def can_search_on(self) -> bool:
        if self.spend_guard.over_hard() or (self.spend_guard.over_tight() and self.deep_more >= 1):
            return False
        plan = self.value_template()
        lists = {plan[0] if plan else None, self.roles.get('search')} - {None}
        return self.clock() < self.limits.wind_down and bool(lists & {t['function']['name'] for t in self.offered()})

    def value_hits(self) -> dict[str, int]:
        if self.store_mode != 'single':
            return {}
        plan = self.value_template()
        if not plan:
            return {}
        tool, _, field = plan
        sx_known = {w.lower() for number in range(1, len(self.items) + 1) for w in self.single_words(number)}
        return self.hits_by_row(tool, field, sx_known)

    def hits_by_row(self, tool, field, sx_known):
        found: dict[str, set[str]] = {}
        for mark, (name, args) in list(self.read_args.items()):
            text = args.get(field) if name == tool else None
            if not isinstance(text, str) or len(text.split()) != 1 or text.strip().lower() not in sx_known:
                continue
            for ident, _ in self.gather_records(self.read_calls.get(mark)):
                found.setdefault(ident, set()).add(text.strip().lower())
        return {ident: len(words) for ident, words in found.items()}

    def narrow_item(self, number: int) -> bool:
        try:
            return any((cover.ends and cover.unread() > 0 for cover in self.sx_claim_sets(number)))
        except Exception:
            return False

    @_part
    def more_pages(self, name: str, args: dict[str, Any], observation: Any) -> str:
        self.paged_obs = []
        if self.store_mode == 'single' and self.several_words(name, args):
            return "\n[Aura] In this store every word of a search lists its own rows: these rows are the words' rows added together in id order, not this item's, so Aura does not page them. Search one rare word (a required value, a brand or shop) and read that result to its end."
        pick = self.brief.get('pick')
        if pick not in ('cheapest', 'most', 'least'):
            return self.deep_any(name, args, observation) or self.sx_deep_several(name, args, observation)
        plan = self.paging(name, observation) if pick in ('cheapest', 'most', 'least') else None
        if not plan:
            return ''
        count, shown, param, value = plan
        if self.id_ordered() and self.order_reach and (count > self.order_reach):
            self.trace.append({'kind': 'pages_over_reach', 'tool': name, 'count': count, 'reach': self.order_reach})
            return f'\n[Aura] This search counts {count} matches; this store lists them in id order and pages only to its first {self.order_reach} rows, so its pages would show just the lowest ids. Narrow it with a word of a required value (or a brand or shop) until it counts {self.order_reach} or fewer, then read every page.'
        given = args.get(param)
        later = given not in (None, 0, 1) if isinstance(given, int) and (not isinstance(given, bool)) else bool(str(given or '').strip())
        if value is None or later or count <= shown:
            return ''
        if pick == 'cheapest' and self.price_ordered(observation):
            return ''
        pages = -(-(count - shown) // shown)
        if pages > self.limits.auto_batch and self.pages_read + self.limits.auto_batch <= self.limits.auto_pages and (self.left() - self.tail() - self.limits.auto_batch >= self.limits.auto_keep):
            pages = self.limits.auto_batch
        if pages > self.limits.auto_batch or self.pages_read + pages > self.limits.auto_pages or self.left() - self.tail() - pages < self.limits.auto_keep:
            return f"\n[Aura] This search matched {count} listings and showed {shown}, in no price order. The pick counts every fitting listing: search with narrower words (the requirement's value) or page on with {param}={_dump(value)}."
        texts, value = self.sx_read_next_pages(pages, param, args, value, name, pick)
        self.trace.append({'kind': 'pages', 'tool': name, 'read': len(texts)})
        rest = f"\n[Aura] {count} listings matched and Aura has read {shown * (len(texts) + 1)} rows of them; narrow the search with the requirement's value or page on to see the rest." if value is not None and texts else ''
        return '\n[Aura read the next pages of this search itself, one step a page]\n' + '\n'.join(texts) + rest if texts else ''

    def sx_read_next_pages(self, pages, param, args, value, name, pick):
        texts = []
        last: tuple[dict[str, Any], Any, set[str]] | None = None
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
            had = set(self.rows)
            self.observe(name, seen)
            last = (call, seen, had)
            self.paged_obs.append(seen)
            shown_text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
            texts.append(f'{param}={_dump(value)}: {shown_text}')
            after = self.paging(name, seen)
            value = after[3] if after else None
            if value is None:
                break
        if last and value is not None and (pick == 'cheapest') and (self.query_words(name, args) > 1):
            for call, seen in self.deep_on(name, last[0], last[1], 'several', [], had=last[2]):
                self.paged_obs.append(seen)
                shown_text = self.show(seen)
                self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
                texts.append(f'{param}={_dump(call.get(param))}: {shown_text}')
                after = self.paging(name, seen)
                value = after[3] if after else None
        return (texts, value)

    def query_words(self, name: str, args: Any) -> int:

        if 0:

            pass
        plan = self.value_template()
        if not plan or name != plan[0] or (not isinstance(args, dict)):
            return 0
        text = args.get(plan[2])
        return len(text.split()) if isinstance(text, str) else 0

    def one_word(self, name: str, args: Any) -> bool:

        if 0:

            pass
        return self.query_words(name, args) == 1

    def page_top(self, name: str, param: str) -> int | None:

        if 0:

            pass
        spec = ((self.schemas.get(name) or {}).get('properties') or {}).get(param) or {}
        top = spec.get('maximum') if isinstance(spec, dict) else None
        return top if isinstance(top, int) and (not isinstance(top, bool)) else None

    def row_meets(self, ident: str, number: int) -> bool:
        item = self.items[number - 1]
        cat_key = self.sx_category_key()
        row = self.rows.get(ident) or self.full.get(ident) or {}
        if cat_key and (not self.owns(item, str(row.get(cat_key) or ''))) or not self.buyable(ident):
            return False
        return self.priced_and_stated(number, ident, row)

    def priced_and_stated(self, number, ident, row):
        cap, price = (self.price_cap(number), self.price_of(ident))
        if cap is not None and price is not None and (price > cap):
            return False
        if ident in self.full:
            return self.clause_needs(ident, number)
        text = _text_words(_dump(row))
        return all((w in text for value, _ in self.sx_value_words(number) for w in _value_tokens(value)))

    def fit_wanting(self) -> list[int]:
        cat_key = self.sx_category_key()
        out = []
        for number in self.unheld_items():
            ids = self.item_ids(number) if cat_key else list(self.seen_order)
            if not any((self.row_meets(i, number) for i in ids)):
                out.append(number)
        return out

    def sx_cheaper_new(self, new: list[str]) -> bool:
        cat_key = self.sx_category_key()
        if not self.price_key or not new:
            return False
        fresh = set(new)
        for number, item in enumerate(self.items, 1):
            mine = lambda i: self.buyable(i) and self.price_of(i) is not None and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or '')))
            found = [self.price_of(i) or 0.0 for i in new if mine(i)]
            if not found:
                continue
            best = self.best_before(fresh, mine, number)
            if best is None or min(found) < best:
                return True
        return False

    def best_before(self, fresh, mine, number):

        if 0:

            pass
        old = [i for i in self.seen_order if i not in fresh and mine(i)]
        fits = [i for i in old if self.row_meets(i, number)]
        best = min((self.price_of(i) or 0.0 for i in fits or old), default=None)
        return best

    @_part
    def deep_on(self, name: str, args: dict[str, Any], seen: Any, where: str, wanting: list[int], stop_at: int | None=None, had: set[str] | None=None) -> list[tuple[dict[str, Any], Any]]:
        page = self.paging(name, seen)
        if not page or page[3] is None:
            return []
        top = self.page_top(name, page[2])
        if where not in ('several', 'changed'):
            count, reach = self.reach_of_search(page, args, name, seen, top)
            if not reach or count > self.limits.deep_spread * reach:
                return []
        if where == 'several' and (not self.sx_cheaper_new([i for i, _ in self.gather_records(seen) if had is not None and i not in had])):
            return []
        args, found, got, page = self.walk_pages(name, args, where, stop_at, seen, top, wanting, page)
        if got:
            self.trace.append({'kind': 'deep_read', 'where': where, 'tool': name, 'args': {k: v for k, v in args.items() if k != page[2]} if page else {}, 'pages': len(got), 'found': found, 'items': wanting, 'count': page[0] if page else None, 'top': top, 'episode': self.deep_more})
        return got

    def reach_of_search(self, page, args, name, seen, top):

        if 0:

            pass
        count, shown, param, value = page
        step = value - args[param] if isinstance(value, int) and isinstance(args.get(param), int) and (not isinstance(args[param], bool)) else 0
        reach = self.store_reach(name, seen) or (0 if top is None else top + shown if step == shown else top * shown if step == 1 else 0)
        return (count, reach)

    def walk_pages(self, name, args, where, stop_at, seen, top, wanting, page):
        got: list[tuple[dict[str, Any], Any]] = []
        walked = {self.call_mark(name, args)}
        found = False
        while len(got) < self.limits.deep_search and self.deep_more < self.limits.deep_episode and (not self.finished) and (not self.spend_guard.over_tight()):
            room = self.change_read_room() if where == 'changed' else self.deep_room(capped=False, keep=self.limits.open_keep)
            if stop_at is not None and self.step >= stop_at or room <= 0:
                break
            page = self.paging(name, seen)
            value = page[3] if page else None
            if value is None or (top is not None and isinstance(value, int) and (not isinstance(value, bool)) and (value > top)):
                break
            call = self.next_page(name, args, seen)
            mark = self.call_mark(name, call) if call else ''
            if not call or mark in walked:
                break
            walked.add(mark)
            args = call
            if mark in self.read_calls:
                seen = self.read_calls[mark]
                continue
            before = set(self.rows)
            reply = self.see(name, call)
            if reply is None:
                break
            seen = reply.get('observation')
            self.deep_more += 1
            got.append((call, seen))
            new = [i for i, _ in self.gather_records(seen) if i not in before]
            if where == 'several':
                if not self.sx_cheaper_new(new):
                    break
            elif any((self.change_meets(i, n) if where == 'changed' else self.row_meets(i, n) for i in new for n in wanting)):
                found = True
                break
        return (args, found, got, page)

    def deep_any(self, name: str, args: dict[str, Any], observation: Any) -> str:
        if not self.one_word(name, args):
            return ''
        wanting = self.fit_wanting()
        if not wanting:
            return ''
        got = self.deep_on(name, args, observation, 'any', wanting)
        if not got:
            return ''
        return self.sx_tell_deep_pages(got, name, wanting)

    def sx_tell_deep_pages(self, got, name, wanting):
        texts = []
        for call, seen in got:
            self.paged_obs.append(seen)
            shown_text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
            page = self.paging(name, seen)
            texts.append(f"{(page[2] if page else 'page')}={_dump(call.get(page[2]) if page else None)}: {shown_text}")
        which = ', '.join((str(n) for n in wanting))
        return f'\n[Aura read the next pages of this search itself, one step a page: no listing shown yet meets the stated rules of item(s) {which}]\n' + '\n'.join(texts)

    def sx_deep_several(self, name: str, args: dict[str, Any], observation: Any) -> str:
        if self.store_mode == 'single' or name not in self.shapes or self.query_words(name, args) < 2 or (self.left() > self.step):
            return ''
        page = self.paging(name, observation)
        if not page or page[3] is None or page[1] <= 0 or (page[0] > NARROW_PAGES * page[1]):
            return ''
        wanting = self.often_searched(observation)
        if not wanting:
            return ''
        got = self.deep_on(name, args, observation, 'any', wanting)
        return self.sx_tell_narrow_pages(got, name, wanting)

    def often_searched(self, observation):
        cat_key = self.sx_category_key()
        sx_labels = {str(row.get(cat_key) or '') for _, row in self.gather_records(observation)} if cat_key else set()
        wanting = [n for n in self.unheld_items() if any((self.owns(self.items[n - 1], label) for label in sx_labels)) and self.searched_for(n) >= NARROW_TRIES]
        return wanting

    def sx_tell_narrow_pages(self, got, name, wanting):
        texts = []
        for call, seen in got:
            self.paged_obs.append(seen)
            shown_text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
            turn = self.paging(name, seen)
            texts.append(f"{(turn[2] if turn else 'page')}={_dump(call.get(turn[2]) if turn else None)}: {shown_text}")
        which = ', '.join((str(n) for n in wanting))
        return f'\n[Aura read the next pages of this search itself, one step a page: item(s) {which} searched {NARROW_TRIES} times or more with no cart line yet]\n' + '\n'.join(texts) if texts else ''

    def searched_for(self, number: int) -> int:
        plan = self.value_template()
        cat_key = self.sx_category_key()
        if not plan or not cat_key:
            return 0
        tool, _, field = plan
        return self.texts_showing(number, tool, field, cat_key)

    def texts_showing(self, number, tool, field, cat_key):
        item = self.items[number - 1]
        texts = set()
        for mark, (name, args) in list(self.read_args.items()):
            text = args.get(field) if name == tool and isinstance(args, dict) else None
            if isinstance(text, str) and text.strip() and any((self.owns(item, str(row.get(cat_key) or '')) for _, row in self.gather_records(self.read_calls.get(mark)))):
                texts.add(text.strip().lower())
        return len(texts)

    def change_any(self, name: str, args: dict[str, Any], observation: Any) -> str:
        if self.brief.get('pick') in ('cheapest', 'most', 'least') or (self.store_mode == 'single' and self.several_words(name, args)):
            return ''
        wanting = self.change_wanting(name, args)
        if not wanting:
            return ''
        got = self.deep_on(name, args, observation, 'changed', wanting)
        return self.sx_tell_changed_pages(got, name, wanting)

    def sx_tell_changed_pages(self, got, name, wanting):
        texts = []
        for call, seen in got:
            self.paged_obs.append(seen)
            shown_text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
            page = self.paging(name, seen)
            texts.append(f"{(page[2] if page else 'page')}={_dump(call.get(page[2]) if page else None)}: {shown_text}")
        which = ', '.join((str(n) for n in wanting))
        return f'\n[Aura read the next pages of this search itself, one step a page: the budget was cut, and no listing shown yet meets the stated rules of item(s) {which} inside it]\n' + '\n'.join(texts) if texts else ''

    def change_cut(self) -> bool:

        if 0:

            pass
        first, now = (self.brief.get('budget'), self.budget)
        number = lambda v: isinstance(v, (int, float)) and (not isinstance(v, bool))
        return number(first) and number(now) and (now < first)

    def change_meets(self, ident: str, number: int) -> bool:

        if 0:

            pass
        if not self.row_meets(ident, number):
            return False
        price, budget = (self.price_of(ident), self.budget)
        if price is None or not isinstance(budget, (int, float)) or isinstance(budget, bool):
            return True
        units = 1 if self.brief.get('budget_scope') == 'each' else self.items[number - 1].qty or 1
        return price * units <= budget + 1e-09

    def change_wanting(self, name: str, args: Any) -> list[int]:

        if 0:

            pass
        plan = self.value_template()
        if not self.change_cut() or not plan or name != plan[0] or (not isinstance(args, dict)) or (not isinstance(args.get(plan[2]), str)):
            return []
        return self.unmet_in_query(args, plan)

    def unmet_in_query(self, args, plan):
        said = _text_words(args[plan[2]])
        cat_key = self.sx_category_key()
        out = []
        for number in self.unheld_items():
            words = {w.lower() for w in self.wanted_words(number)}
            if not words or not words <= said:
                continue
            ids = self.item_ids(number) if cat_key else list(self.seen_order)
            if not any((self.change_meets(i, number) for i in ids)):
                out.append(number)
        return out

    def change_read_room(self) -> int:
        if self.finished or self.rushed():
            return 0
        keep = self.closing_keep()
        if not self.cart_ids():
            keep -= len(self.sx_cart_calls({'#in': 1}, ['#out']) or ('#out', '#in'))
        return max(0, self.left() - keep - self.limits.open_keep)

    def closing_keep(self) -> int:
        short = self.unheld_items()
        writes = len(self.sx_cart_calls({f'#{n}': 1 for n in short}, []) or short) if short else 0
        swap = len(self.sx_cart_calls({'#in': 1}, ['#out']) or ('#out', '#in'))
        return writes + swap + 2 * self.tail()

    def scan_read_room(self) -> int:
        if self.finished or self.rushed() or self.clock() > self.scan_by():
            return 0
        return max(0, (self.left() - self.closing_keep()) // 2)

    def can_open(self) -> bool:

        if 0:

            pass
        offered = {t['function']['name'] for t in self.offered()}
        return bool(offered & {self.facts_tool(), self.roles.get('open'), self.roles.get('offer'), self.roles.get('compare')} - {None})

    def row_name(self, ident: str, title: str | None) -> str:

        if 0:

            pass
        name = str((self.rows.get(ident) or {}).get(title) or '').strip() if title else ''
        return f' ({name[:60]})' if name else ''

    @_part
    def sx_read_set(self, cover: _Cover, room: int) -> int:
        spent = 0
        args = cover.next
        walked: set[str] = set()
        before: dict[str, Any] | None = None
        sx_known: Any = None
        while args and spent < room and (not self.finished):
            mark = self.call_mark(cover.tool, args)
            if mark in walked:
                break
            walked.add(mark)
            seen = self.read_calls.get(mark)
            if seen is None:
                if before is not None:
                    self.foresee_pages(cover.tool, before, args, sx_known, lambda more: spent + more < room, walked, None)
                reply = self.see(cover.tool, args)
                spent += 1
                if reply is None:
                    break
                seen = reply.get('observation')
            before, sx_known = (args, seen)
            args = self.next_page(cover.tool, args, seen)
        return spent

    @_soft(0)
    def count_unread_pages(self, numbers: list[int], room: int, buying: bool | None=None) -> int:
        spent = 0
        had = set(self.rows)
        tried: set[str] = set()
        learn = {w for number in numbers for w in self.wanted_words(number)}
        while spent < room and (not self.finished):
            sets = self.sets_to_read(numbers, learn, buying, tried)
            if not sets:
                break
            words = (lambda c: len(learn & _text_words(' '.join((v for v in c.args.values() if isinstance(v, str)))))) if buying is False and self.store_mode != 'single' else lambda c: 0
            cover = min(sets, key=lambda c: (-words(c), c.unread(), c.step))
            tried.add(cover.mark)
            spent += self.sx_read_set(cover, room - spent)
        return self.note_read_on(had, spent, tried)

    def sets_to_read(self, numbers, learn, buying, tried):
        sets = [c for number in numbers for c in self.sx_claim_sets(number, learn, buying) if c.next is not None and c.mark not in tried and (not (self.store_mode == 'single' and self.several_words(c.tool, c.args)))]
        return sets

    def note_read_on(self, had, spent, tried):

        if 0:

            pass
        self.claim_rows.update((i for i in self.rows if i not in had))
        if spent:
            self.trace.append({'kind': 'read_on', 'steps': spent, 'sets': len(tried), 'new_rows': len(set(self.rows) - had)})
        return spent

    @_part
    def walk_below(self, tool: str, listing: dict[str, Any], cap: str, room: int, line: str, price: float) -> int:
        cat_key = self.sx_category_key()
        shelf = self.row_kind(line, cat_key)
        need = int(price) - 1 if float(price).is_integer() else int(price)
        top = need + 1
        mine = self.call_mark(tool, listing)
        spent = 0
        tried: set[int] = set()
        while spent < room and (not self.finished) and (not self.rushed()):
            sx_ledger = self.sx_coverage()
            sets = {c.cap: c for c in sx_ledger if c.tool == tool and c.cap is not None and (c.plain == mine)}
            done = max((limit for limit, c in sets.items() if c.whole()), default=None)
            if done is not None and done >= need:
                break
            if not any((need <= limit <= top for limit in sets)):
                limit = top
            else:
                above, cover, ordered = self.sx_next_ceiling(sets, top, done)
                if cover.next is not None and (ordered or (cover.pages_left() <= room - spent and (not cover.reach or (cover.count or 0) <= cover.reach))):
                    took = self.sx_read_set(cover, 1 if ordered else room - spent)
                    spent += took
                    if not took:
                        break
                    continue
                floor = self.shelf_floor(done, cat_key, shelf)
                if floor is None:
                    break
                limit = self.change_cap(line, cover, floor, above, room - spent, int((floor + above) // 2))
                if limit >= above or (done is not None and limit <= done) or limit in sets:
                    break
            if limit < 1 or limit in tried:
                break
            tried.add(limit)
            faults: list[str] = []
            args = _shape({**listing, cap: limit}, self.schemas.get(tool), 'args', faults)
            if faults:
                break
            reply = self.see(tool, args)
            spent += 1
            if reply is None:
                break
            seen = reply.get('observation')
            rows = self.gather_records(seen)
            self.trace.append({'kind': 'list_below', 'line': line, 'price': price, 'limit': limit, 'rows': len(rows), 'of': self.reported_count(tool, seen)})
            if any(((self.price_of(i) or 0) > limit for i, _ in rows)):
                break
            if rows and (not self.paging(tool, seen)) or (not rows and limit == top):
                break
        return spent + self.sx_walk_deeper(tool, mine, top, self.item_number(line))

    def sx_next_ceiling(self, sets, top, done):
        above = min((limit for limit, c in sets.items() if not c.whole() and limit <= top and (done is None or limit > done)))
        cover = sets[above]
        prices = [self.price_of(i) for i in cover.ids]
        ordered = len(prices) >= 3 and None not in prices and all((a <= b for a, b in zip(prices, prices[1:])))
        return (above, cover, ordered)

    def shelf_floor(self, done, cat_key, shelf):

        if 0:

            pass
        floor = done if done is not None else min((p for i, row in self.rows.items() if str(row.get(cat_key) or '').strip().lower() == shelf for p in [self.price_of(i)] if p is not None), default=None)
        return floor

    def sx_walk_deeper(self, tool: str, mine: str, top: int, number: int=0) -> int:
        room = self.deep_room(keep=self.limits.open_keep)
        if room <= 0:
            return 0
        cover, deep, sx_known, whole = self.sx_ceiling_to_deepen(tool, mine, top, room)
        if cover is None:
            return 0
        if whole or not deep:
            took = self.sx_read_set(cover, cover.pages_left() if whole else 1)
        else:
            took = self.sx_read_to_reach(cover, sx_known[cover.mark], room, number)
        self.deep_read += took
        if took:
            self.trace.append({'kind': 'deep_read', 'where': 'walk', 'cap': cover.cap, 'pages': took, 'whole': bool(whole), 'count': cover.count, 'reach': cover.reach or sx_known[cover.mark], 'to_reach': bool(deep and (not whole))})
        return took

    def sx_ceiling_to_deepen(self, tool, mine, top, room):
        sets = [c for c in self.sx_coverage() if c.tool == tool and c.cap is not None and (c.plain == mine) and (c.cap < top) and (not c.whole()) and (c.next is not None)]
        sx_known = {c.mark: c.reach or self.ceiling_reach(tool) for c in sets}
        whole = [c for c in sets if sx_known[c.mark] and (c.count or 0) <= sx_known[c.mark] and (c.pages_left() <= room)]
        deep = [c for c in sets if not whole and sx_known[c.mark] and ((c.count or 0) > sx_known[c.mark]) and (len(c.ids) < sx_known[c.mark]) and _id_rising(c.ids)]
        cover = min(whole or deep or sets, key=lambda c: c.cap, default=None)
        return (cover, deep, sx_known, whole)

    def ceiling_reach(self, tool: str) -> int:

        if 0:

            pass
        own = max((self.store_reach(name, self.read_calls.get(mark)) for mark, (name, _) in list(self.read_args.items()) if name == tool), default=0)
        return own or self.order_reach

    def sx_read_to_reach(self, cover: _Cover, reach: int, room: int, number: int) -> int:
        size = cover.size or 1
        pages = min(room, -(-(reach - len(cover.ids)) // size))
        spent = 0
        while spent < pages and cover is not None and (cover.next is not None) and (not self.finished):
            had = set(self.rows)
            took = self.sx_read_set(cover, 1)
            if not took:
                break
            spent += took
            new = [i for i in self.rows if i not in had]
            if number and any((self.row_meets(i, number) for i in new)):
                break
            cover = next((c for c in self.sx_coverage() if c.mark == cover.mark), None)
        return spent

class SearchCaps:

    def _state(self) -> None:
        self._boot_searchcaps = 0
        self.unsaid_sent: set[str] = set()
        self.shelf_probes = 0
        self.wider_held = False

    def cap_ignored(self, name: str, args: dict[str, Any], observation: Any) -> str:
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def priced(key: str) -> bool:
            spec = props.get(key) if isinstance(props.get(key), dict) else {}
            return bool(re.search('price|cost|amount|budget|spend|money', key + ' ' + str(spec.get('description') or ''), re.I))
        limits = self.cap_keys(name)
        caps = [k for k, v in args.items() if k in props and isinstance(v, (int, float)) and (not isinstance(v, bool)) and (re.search('max|most|under|below|limit|cap|upto|up_to', k, re.I) and priced(k) or (k in limits[:1] and len(limits) == 1))]
        if not caps or not self.price_key:
            return ''
        caps.sort(key=lambda k: args[k])
        cap = args[caps[0]]
        over = [i for i, _ in self.gather_records(observation) if (self.price_of(i) or 0) > cap]
        if not over:
            return ''
        return self.sx_cap_hint(args, props, caps, cap, over)

    def sx_cap_hint(self, args, props, caps, cap, over):
        modes = {k: v for k, v in args.items() if isinstance(v, str) and isinstance((props.get(k) or {}).get('enum'), list)}
        sx_others = {k: [o for o in props[k]['enum'] if o != v] for k, v in modes.items()}
        hint = '; list the category with ' + ', '.join((f'{k}={_dump(o[0])}' for k, o in sx_others.items() if o)) + f' and the same {caps[0]} to see only cheaper listings' if any(sx_others.values()) else ''
        return f'\n[Aura] This search did not apply {caps[0]}={cap:g}: {len(over)} of its rows cost more{hint}.'

    def cheapest_here(self, observations: list[Any]) -> str:

        if 0:

            pass
        if self.brief.get('pick') != 'cheapest' or not self.price_key:
            return ''
        rows = self.priced_buyable(observations)
        if len(rows) < 2:
            return ''
        return '\n[Aura] buyable rows here, cheapest first: ' + ', '.join((f'{i} ({p:g})' + self.row_mark(i) for p, i in sorted(rows)[:6]))

    def priced_buyable(self, observations):
        found = {i for seen in observations for i, _ in self.gather_records(seen)}
        rows = [(self.price_of(i), i) for i in found if self.buyable(i) and self.price_of(i) is not None]
        return rows

    def sx_wider_hold(self) -> str:
        if self.wider_held or self.brief.get('pick') != 'cheapest' or self.left() < self.limits.wider_keep + self.limits.wider_each * len(self.items):
            return ''
        self.wider_held = True
        lines = [f'{i} at {self.price_of(i):g}' for i in self.cart_ids() if self.price_of(i) is not None]
        return f"Not run yet (no step used). {self.left()} steps are left and the pick is the cheapest. Searches may read only part of a listing, so a requirement's value finds only some of the fitting listings, and rows come in no price order. Before checking out, run a few more searches for each item under other names for the product (its plain one-word name, synonyms, words from fitting titles you have seen) and look only at buyable rows priced below the cart's line" + (f" ({'; '.join(lines)})" if lines else '') + '; read the attributes of the cheapest such rows, swap in any that fits, then check out.'

    def shelf_by_use(self, tool: str) -> tuple[list[str], list[str]]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        plan = self.value_template()
        turns = {self.page_args.get(tool), (self.shapes.get(tool) or {}).get('next_arg')}
        open_ = [k for k in _free_texts(props) if k not in turns and (not re.search(QUERY_WORDS, _snake(k), re.I)) and (not (plan and plan[0] == tool and (plan[2] == k)))]
        cat_key = self.sx_category_key()
        if not cat_key:
            return ([], [])
        shown: list[str] = []
        other: set[str] = set()
        for mark, (name, args) in list(self.read_args.items()):
            rows = self.gather_records(self.read_calls.get(mark)) if name == tool else []
            sx_labels = {self.row_kind(i, cat_key) for i, _ in rows}
            for key in open_ if rows else ():
                value = args.get(key)
                if not isinstance(value, str) or not value.strip():
                    continue
                if sx_labels == {value.strip().lower()}:
                    shown.append(key)
                elif value.strip().lower() not in sx_labels:
                    other.add(key)
        shown = [k for k in dict.fromkeys(shown) if k not in other]
        rest = [k for k in open_ if k not in other and k not in shown]
        return (shown, sorted(rest, key=lambda k: bool(re.search(MAKER_ARG, _snake(k), re.I))))

    @_soft(False)
    def probe_shelf(self, lines: list[str]) -> bool:
        cat_key = self.sx_category_key()
        if self.brief.get('pick') != 'cheapest' or not cat_key or self.sx_cap_template():
            return bool(self.sx_cap_template())
        line = next((i for i in lines if (self.price_of(i) or 0) >= 2 and (self.rows.get(i) or {}).get(cat_key)), None)
        if line is None:
            return False
        label = str((self.rows.get(line) or {}).get(cat_key))
        price = self.price_of(line) or 0.0
        top = int(price) if float(price).is_integer() else int(price) + 1
        for tool in list(self.schemas):
            if not self.cap_keys(tool):
                continue
            for key in self.shelf_by_use(tool)[1]:
                if self.shelf_probes >= self.limits.shelf_probes or self.finished or self.scan_read_room() < 1:
                    return False
                plan = self.sx_cap_template({tool: key})
                if not plan or plan[0] != tool or plan[2] != key:
                    continue
                faults: list[str] = []
                args = _shape({**plan[1], key: label, plan[3]: top}, self.schemas.get(tool), 'args', faults)
                if faults:
                    continue
                self.shelf_probes += 1
                reply = self.see(tool, args)
                held = key in self.shelf_by_use(tool)[0]
                self.trace.append({'kind': 'shelf_probe', 'tool': tool, 'arg': key, 'held': held})
                if reply is None:
                    return False
                if held:
                    return self.sx_cap_template() is not None
        return False

    def sx_cap_template(self, trial: dict[str, str] | None=None) -> tuple[str, dict[str, Any], str, str] | None:
        for tool, schema in self.schemas.items():
            props = (schema or {}).get('properties') or {}
            caps = self.cap_keys(tool)
            shelves = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and ('enum' not in v) and re.search(SHELF_ARG, _snake(k), re.I)]
            if len(caps) == 1 and (not shelves):
                shelves = [trial[tool]] if trial and tool in trial else self.shelf_by_use(tool)[0]
            if len(caps) != 1 or len(shelves) != 1:
                continue
            learned = [(dict(mode), held) for (key, mode), held in self.cap_modes(tool).items() if key == caps[0]]
            options_args = [k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and (len(v['enum']) >= 2)]
            single = len(options_args) == 1 and options_args[0] in ((schema or {}).get('required') or [])
            base: dict[str, Any] = {}
            for key, spec in props.items():
                options = spec.get('enum') if isinstance(spec, dict) else None
                if not isinstance(options, list) or len(options) < 2:
                    continue
                pick = next((mode[key] for mode, held in learned if held and key in mode), None)
                if pick is None:
                    pick = self.sx_mode_by_use(key, shelves, props, options, single, tool)
                pick = self.skip_spoiled(single, key, learned, pick, options)
                if pick is None:
                    return None
                base[key] = pick
            return (tool, base, shelves[0], caps[0])
        return None

    def sx_mode_by_use(self, key, shelves, props, options, single, tool):
        pick = next((a[key] for a in reversed(self.searched) if shelves[0] in a and key in a and (not any((k != shelves[0] and (not (isinstance(props.get(k), dict) and 'enum' in props[k])) and isinstance(v, str) and v.strip() and re.search(QUERY_WORDS, _snake(k), re.I) for k, v in a.items())))), None)
        named = [o for o in options if isinstance(o, str) and re.search(LIST_MODE, o, re.I)]
        worded = {a[key] for a in self.searched if key in a and any((isinstance(v, str) and v.strip() and re.search(QUERY_WORDS, _snake(k), re.I) for k, v in a.items()))}
        unworded = [o for o in options if o not in worded]
        pick = pick if pick is not None else named[0] if len(named) == 1 else unworded[0] if single and worded and (len(unworded) == 1) else None
        if pick is None and single and (len(options) == 2):
            told = self.brief.get('search_words') if isinstance(self.brief.get('search_words'), dict) else {}
            words_mode = (told.get('args') or {}).get(key) if isinstance(told.get('args'), dict) and told.get('tool') in (None, tool) else None
            pick = next((o for o in options if o != words_mode), None) if words_mode in options else None
        return pick

    def skip_spoiled(self, single, key, learned, pick, options):

        if 0:

            pass
        spoiled = {mode[key] for mode, held in learned if not held and key in mode} if single else set()
        if spoiled and (pick is None or pick in spoiled):
            rest = [o for o in options if o not in spoiled]
            pick = rest[0] if len(rest) == 1 else None
        return pick

    def cap_keys(self, tool: str) -> list[str]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_kinds(v)) and (not re.search(CAP_NOT, k, re.I)) and (not re.search(CAP_LOW, _snake(k), re.I))]
        return self.sx_cap_group(tool, numbers, props)

    def sx_cap_group(self, tool, numbers, props):
        shown = self.cap_modes(tool)
        held = {key for (key, _), ok in shown.items() if ok}
        named = [k for k in numbers if re.search(CAP_ARG, _snake(k), re.I)]
        priced = [k for k in numbers if re.search(CAP_PRICED, _snake(k) + ' ' + str(props[k].get('description') or ''), re.I)]
        for group in ([k for k in numbers if k in held], [k for k in named if k in priced], priced, named, self.unsaid_numbers(tool)):
            if group:
                return group
        return []

    def unsaid_numbers(self, tool: str) -> list[str]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        unsaid = self.sx_unsaid_args(tool, props)
        shown = self.cap_modes(tool)
        failed = {key for (key, _), ok in shown.items() if not ok} - {key for (key, _), ok in shown.items() if ok}
        return [k for k in unsaid if k not in failed] if len(unsaid) == 1 else []

    def sx_unsaid_args(self, tool, props):
        turns = {self.page_args.get(tool), (self.shapes.get(tool) or {}).get('next_arg')}
        numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_kinds(v)) and (k not in turns)]
        told = CAP_ARG + '|' + CAP_LOW
        unsaid = [k for k in numbers if not str(props[k].get('description') or '').strip() and (not re.search(CAP_NOT + '|' + CAP_PRICED, k, re.I)) and (not re.search(told, _snake(k), re.I))]
        return unsaid

    def cap_modes(self, tool: str) -> dict[tuple[str, tuple[tuple[str, Any], ...]], bool]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        cat_key = self.sx_category_key()
        out: dict[tuple[str, tuple[tuple[str, Any], ...]], bool] = {}
        prices = self.prices_by_kind(cat_key)
        for mark, (name, args) in self.read_args.items():
            if name != tool:
                continue
            rows = [i for i, _ in self.gather_records(self.read_calls.get(mark))]
            shown = [self.price_of(i) for i in rows]
            if not rows or None in shown:
                continue
            mode = self.mode_of_call(args, props)
            sx_labels = {self.row_kind(i, cat_key) for i in rows} if cat_key else set()
            for key, value in args.items():
                if key not in props or isinstance(value, bool) or (not isinstance(value, (int, float))):
                    continue
                pool = [p for label in sx_labels for p in prices.get(label, [])]
                if max(shown) > value:
                    out[key, mode] = False
                elif out.get((key, mode)) is not False and pool and ((sum((p <= value for p in pool)) / len(pool)) ** len(rows) < CAP_CHANCE):
                    out[key, mode] = True
        return out

    def prices_by_kind(self, cat_key):

        if 0:

            pass
        prices: dict[str, list[float]] = {}
        for ident, row in self.rows.items():
            price = self.price_of(ident)
            if price is not None:
                prices.setdefault(str(row.get(cat_key) or '').strip().lower() if cat_key else '', []).append(price)
        return prices

    def mode_of_call(self, args, props):

        if 0:

            pass
        mode = tuple(sorted(((k, v) for k, v in args.items() if isinstance(props.get(k), dict) and isinstance(props[k].get('enum'), list) and isinstance(v, (str, int, float)))))
        return mode

    def sx_coverage(self, learn: set[str] | None=None) -> list[_Cover]:
        cat_key = self.sx_category_key()
        caps: dict[str, list[str]] = {}
        sets: dict[str, _Cover] = {}
        first: dict[str, tuple[dict[str, Any], Any]] = {}
        reach: dict[str, int] = {}
        for mark, (tool, args) in list(self.read_args.items()):
            seen = self.read_calls.get(mark)
            if learn and tool not in self.shapes and learn & _text_words(' '.join((v for v in args.values() if isinstance(v, str)))):
                self.paging(tool, seen)
            shape = self.shapes.get(tool)
            if not shape:
                continue
            cover, key = self.cover_of_call(shape, tool, args, sets, first, mark, seen)
        for key, cover in sets.items():
            tool = cover.tool
            args, seen = first[key]
            walked = {self.call_mark(tool, args)}
            nexts: list[Any] = []
            while True:
                page = self.paging(tool, seen)
                if not page or page[3] is None:
                    cover.ends = bool(page)
                    break
                nexts.append(page[3])
                after = self.next_page(tool, args, seen)
                mark = self.call_mark(tool, after) if after else ''
                if not after or mark in walked:
                    break
                walked.add(mark)
                if mark not in self.read_calls:
                    cover.next = after
                    break
                args, seen = (after, self.read_calls[mark])
            reach[tool] = max(reach.get(tool, 0), len(cover.ids) if cover.ends and cover.count is not None and (len(cover.ids) < cover.count) else 0, self.reach_rows(tool, nexts, cover.size))
            self.sx_describe_cover(cat_key, cover, tool, caps)
        for cover in sets.values():
            cover.reach = reach.get(cover.tool, 0)
            if cover.cap is not None:
                self.known_under_cap(sets, cover)
        return list(sets.values())

    def cover_of_call(self, shape, tool, args, sets, first, mark, seen):
        turn = shape.get('next_arg') or self.page_args.get(tool)
        plain = {k: v for k, v in args.items() if k != turn}
        key = self.call_mark(tool, plain)
        cover = sets.get(key)
        if cover is None:
            cover = sets[key] = _Cover(tool, plain, key)
        if key not in first or mark == key:
            first[key] = (args, seen)
        rows = [i for i, _ in self.gather_records(seen)]
        cover.ids += [i for i in dict.fromkeys(rows) if i not in cover.ids]
        cover.size = max(cover.size, len(rows))
        cover.step = max(cover.step, (self.read_at.get(mark) or (0, 0))[1])
        count = self.reported_count(tool, seen)
        cover.count = count if count is not None else cover.count
        return (cover, key)

    def sx_describe_cover(self, cat_key, cover, tool, caps):
        for label in {str((self.rows.get(i) or {}).get(cat_key) or '') for i in cover.ids} if cat_key else ():
            if self.owner_of(label):
                cover.sx_labels.setdefault(self.owner_of(label), set()).add(label.strip().lower())
        cover.items = set(cover.sx_labels)
        if tool not in caps:
            caps[tool] = self.cap_keys(tool)
        limit = cover.args.get(caps[tool][0]) if len(caps[tool]) == 1 else None
        if isinstance(limit, (int, float)) and (not isinstance(limit, bool)):
            cover.cap = float(limit)
            cover.plain = self.call_mark(tool, {k: v for k, v in cover.args.items() if k != caps[tool][0]})
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        words = [f'"{v.strip()}"' if isinstance(v, str) else f'{k} {v:g}' for k, v in cover.args.items() if isinstance(v, str) and v.strip() and ('enum' not in (props.get(k) or {})) or (isinstance(v, (int, float)) and (not isinstance(v, bool)))]
        cover.said = ', '.join(words) or tool
        cover.sx_known = len(cover.ids)

    def known_under_cap(self, sets, cover):
        shown = {i for c in sets.values() if c.cap is not None and c.tool == cover.tool and (c.plain == cover.plain) for i in c.ids}
        cover.sx_known = max(cover.sx_known, sum((1 for i in shown if (self.price_of(i) if self.price_of(i) is not None else cover.cap + 1) <= cover.cap)))

    def reach_rows(self, tool: str, nexts: list[Any], size: int) -> int:

        if 0:

            pass
        shape = self.shapes.get(tool) or {}
        spec = ((self.schemas.get(tool) or {}).get('properties') or {}).get(shape.get('next_arg') or '') or {}
        top = spec.get('maximum') if isinstance(spec, dict) else None
        return self.rows_to_top(nexts, top, size)

    def rows_to_top(self, nexts, top, size):

        if 0:

            pass
        whole = [v for v in nexts[:2] if isinstance(v, int) and (not isinstance(v, bool))]
        if len(whole) < 2 or whole[1] <= whole[0] or (not isinstance(top, int)) or isinstance(top, bool) or (size <= 0):
            return 0
        return ((top - whole[0]) // (whole[1] - whole[0]) + 2) * size

    def below_read(self, line: str) -> bool:
        plan = self.sx_cap_template()
        cat_key = self.sx_category_key()
        price = self.price_of(line)
        label = str((self.rows.get(line) or {}).get(cat_key) or '') if cat_key else ''
        if not plan or price is None or (not label):
            return False
        tool, base, shelf, _ = plan
        return self.cap_read_whole(price, tool, shelf, base, label)

    def cap_read_whole(self, price, tool, shelf, base, label):
        top = int(price) - 1 if float(price).is_integer() else int(price)
        mine = self.call_mark(tool, {**base, shelf: label})
        same = [c for c in self.sx_coverage() if c.tool == tool and c.plain == mine]
        works = any((c.ids for c in same))
        return any((c.cap is not None and c.cap >= top and c.whole() and (c.count or works) for c in same))

    def sx_claim_sets(self, number: int, learn: set[str] | None=None, buying: bool | None=None) -> list[_Cover]:
        cat_key = self.sx_category_key()
        lines = self.held_lines(buying, number)
        if lines and self.brief.get('pick') != 'cheapest':
            return []
        read = {self.row_kind(i, cat_key) for i in lines} if lines and all((self.below_read(i) for i in lines)) else set()
        left = [c for c in self.sx_coverage(learn) if number in c.items and c.unread() > 0 and (not read or c.sx_labels[number] - read)]
        return sorted(left, key=lambda c: (c.unread(), c.step))

    def held_lines(self, buying, number):
        lines = [i for i in self.cart_ids() if self.item_number(i) == number and (self.sx_held_units(i) or 0) > 0] if buying is not False else []
        return lines

    @_soft(0)
    def list_below(self, cart: list[str], room: int | None=None) -> int:
        plan = self.sx_cap_template()
        cat_key = self.sx_category_key()
        if not plan and cat_key and self.probe_shelf(cart):
            plan = self.sx_cap_template()
        if not plan or not cat_key:
            return 0
        tool, base, shelf, cap = plan
        lines = self.priced_lines(cat_key, cart)
        had = set(self.rows)
        spent = 0
        for at, (line, price, label) in enumerate(lines):
            share = (self.scan_read_room() if room is None else room - spent) // (len(lines) - at)
            spent += self.walk_below(tool, {**base, shelf: label}, cap, share, line, price)
        self.claim_rows.update((i for i in self.rows if i not in had))
        return spent

    def priced_lines(self, cat_key, cart):

        if 0:

            pass
        lines = [(line, price, str((self.rows.get(line) or {}).get(cat_key) or '')) for line in cart for price in [self.price_of(line)] if price is not None and price >= 2]
        lines = [entry for entry in lines if entry[2]]
        return lines

    @_soft('')
    def sx_unsaid_hold(self, name: str, args: dict[str, Any]) -> str:
        keys = [k for k in self.unsaid_numbers(name) if isinstance(args.get(k), (int, float)) and (not isinstance(args.get(k), bool))]
        schema = self.schemas.get(name) or {}
        if not keys or keys[0] in (schema.get('required') or []):
            return ''
        key = keys[0]
        props = schema.get('properties') or {}
        if not any((isinstance(v, str) and v.strip() and ('enum' not in (props.get(k) or {})) for k, v in args.items() if k != key)):
            return ''
        mark = self.call_mark(name, args)
        if mark in self.unsaid_sent:
            return ''
        again = f'Send this same call again and it runs exactly as written; the same call without {key} shows all its rows.'
        if not any((ok and k == key for (k, _), ok in self.cap_modes(name).items())):
            self.unsaid_sent.add(mark)
            self.trace.append({'kind': 'unsaid_held', 'arg': key, 'value': args[key], 'shown': False})
            return f'Not run (no step used): the tool does not say what {key} does, and no search here has shown it yet. If it is a price ceiling, this call shows only listings priced at {args[key]:g} or less and hides every other one; whether it is something else (a number of rows, say) is not known. ' + again
        return self.sx_hold_low_cap(args, key, mark, again)

    def sx_hold_low_cap(self, args, key, mark, again):
        prices = [p for p in (self.price_of(i) for i in self.rows) if p is not None]
        if not prices or args[key] >= min(prices):
            return ''
        self.unsaid_sent.add(mark)
        self.trace.append({'kind': 'unsaid_held', 'arg': key, 'value': args[key], 'shown': True})
        cap = self.budget if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) and (self.budget > args[key]) else None
        return f'Not run (no step used): searches here have shown that {key} is a price ceiling, and no listing seen costs {args[key]:g} or less (the lowest price seen is {min(prices):g}), so this call would likely show nothing. ' + (f'The budget is {cap:g}: {key}={cap:g} keeps every listing within it. ' if cap is not None else '') + again

    @_soft('')
    def unsaid_note(self, name: str, args: dict[str, Any], observation: Any) -> str:
        keys = [k for k in self.unsaid_numbers(name) if isinstance(args.get(k), (int, float)) and (not isinstance(args.get(k), bool))]
        if not keys or self.call_mark(name, args) not in self.unsaid_sent or (not self.empty_page(observation)):
            return ''
        return f'\n[Aura] This call ran as written and showed no row. If {keys[0]} is a price ceiling, nothing this search matches costs {args[keys[0]]:g} or less; the same call without {keys[0]} shows all its rows.'

class SearchRank:

    def _state(self) -> None:
        self._boot_searchrank = 0
        self.walked: set[str] = set()
        self.claim_rows: set[str] = set()
        self.claim_told: set[str] = set()
        self.cheaper_marks: set[str] = set()
        self.value_rows: set[str] = set()
        self.rank_marks: set[str] = set()
        self.change_walked: set[str] = set()
        self.row_verdicts: dict[str, tuple[tuple[str, ...], int, bool]] = {}
        self.near_held: set[str] = set()
        self.near_seen: set[str] = set()

    def rank_claims(self, new: list[str], number: int) -> None:

        if 0:

            pass
        wanted = self.wanted_words(number)
        new.sort(key=lambda i: -len(wanted & _text_words(_dump(self.rows.get(i) or {}))))
        hits = self.value_hits()
        if hits:
            new.sort(key=lambda i: -hits.get(i, 0))
        self.claim_told.update(new)

    def wanted_words(self, number: int) -> set[str]:
        return {w for value, _ in self.sx_value_words(number) for w in _value_tokens(value)} if number else set()

    @_soft('')
    def first_lines(self) -> str:
        cat_key = self.sx_category_key()
        if self.brief.get('pick') != 'cheapest' or not cat_key:
            return ''
        if not self.sx_cap_template() and (not self.probe_shelf(self.cart_ids())):
            return ''
        before = len(self.walked)
        new = self.unwalked_lines(cat_key)
        if not new:
            return ''
        self.list_below(new, self.scan_read_room() * len(new) // max(len(new), len(self.items) - before))
        self.open_under_lines(new, cat_key)
        return self.below_cart(True)

    def unwalked_lines(self, cat_key):

        if 0:

            pass
        new = []
        for line in self.cart_ids():
            label = self.row_kind(line, cat_key)
            if label and label not in self.walked and (self.price_of(line) is not None):
                self.walked.add(label)
                new.append(line)
        return new

    def open_under_lines(self, new, cat_key):
        cart = self.cart_ids()
        cheap = [i for line in new for price in [self.price_of(line)] if price is not None for i in self.open_order(sorted(self.drop_misfits(self.underprice_pool(cart, cat_key, self.row_kind(line, cat_key), price), self.item_number(line)), key=lambda i: self.price_of(i) or 0.0), self.item_number(line))[:self.limits.rank_opens]]
        self.rank_open(list(dict.fromkeys(cheap)), self.closing_keep(), 'below')

    @_part
    def change_walk(self) -> str:
        cat_key = self.sx_category_key()
        if self.brief.get('pick') != 'cheapest' or not cat_key or (not self.sx_cap_template()) or self.finished or self.rushed():
            return ''
        lines = self.changed_lines(cat_key)
        if not lines:
            return ''
        self.change_walked.update((self.change_key(self.item_number(line)) for line in lines))
        room = self.scan_read_room()
        if room < 2:
            return ''
        spent = self.list_below(lines, room)
        self.open_under_changed(lines, cat_key)
        self.trace.append({'kind': 'change_walk', 'lines': lines, 'room': room, 'steps': spent, 'left': self.left()})
        below = self.below_cart(True)
        return '\n[Aura] A requirement of a carted item was dropped, so Aura listed the shelf below its cart line. ' + below if below else ''

    def changed_lines(self, cat_key):

        if 0:

            pass
        lines = []
        for line in self.cart_ids():
            number = self.item_number(line)
            if number and self.changed_item(number) and (self.change_key(number) not in self.change_walked) and (self.price_of(line) is not None) and self.row_kind(line, cat_key):
                lines.append(line)
        return lines

    def open_under_changed(self, lines, cat_key):
        cart = self.cart_ids()
        cheap = [i for line in lines for price in [self.price_of(line)] if price is not None for i in sorted(self.drop_misfits(self.underprice_pool(cart, cat_key, self.row_kind(line, cat_key), price), self.item_number(line)), key=lambda i: self.price_of(i) or 0.0)[:self.limits.rank_opens]]
        self.rank_open(list(dict.fromkeys(cheap)), self.closing_keep(), 'change')

    def change_seen(self, had: set[str]) -> None:
        kinds = set(self.walked) - had
        cat_key = self.sx_category_key()
        self.change_walked.update((self.change_key(n) for i in self.cart_ids() for n in [self.item_number(i)] if n and self.changed_item(n) and cat_key and (self.row_kind(i, cat_key) in kinds)))

    def cheaper_rows(self) -> list[str]:
        if self.brief.get('pick') != 'cheapest':
            return []
        mark = self.cart_mark() + f'#{self.version}'
        cat_key = self.sx_category_key()
        if mark in self.cheaper_marks or not cat_key:
            return []
        self.cheaper_marks.add(mark)
        cart = self.cart_ids()
        self.read_below_cart(cart)
        cheap, picks = self.cheaper_picks(cart, cat_key)
        read = self.open_fact_pages(picks, self.closing_keep())
        return read + self.rank_open([i for i in cheap if i not in picks], self.closing_keep(), 'cheaper')

    def read_below_cart(self, cart):
        room = self.scan_read_room()
        if room and (not self.rushed()):
            room = max(room, self.left() - self.closing_keep() - self.limits.scan_keep)
        room -= self.list_below(cart, room)
        self.count_unread_pages(sorted({self.item_number(line) for line in cart} - {0}), room)

    def cheaper_picks(self, cart, cat_key):
        picks: list[str] = []
        cheap: list[str] = []
        room = self.compare_room() if self.compare_facts() is True else 0
        for line in cart:
            price = self.price_of(line)
            kind = self.row_kind(line, cat_key)
            if price is None or not kind:
                continue
            pool = self.underprice_pool(cart, cat_key, kind, price)
            pool.sort(key=lambda i: self.price_of(i) or 0.0)
            wanted = self.wanted_words(self.item_number(line))
            pool.sort(key=lambda i: -len(wanted & _text_words(_dump(self.rows.get(i) or {}))))
            pool = self.drop_misfits(pool, self.item_number(line))
            lowest = [i for i in pool if i in self.value_rows][:1]
            self.judge_rows(sorted(pool, key=lambda i: self.price_of(i) or 0.0), self.item_number(line))
            pool = self.open_order(lowest + [i for i in pool if i not in lowest], self.item_number(line), False)
            picks += [i for i in pool[:room or 2] if i not in picks]
            cheap += [i for i in self.open_order(sorted(pool, key=lambda i: self.price_of(i) or 0.0), self.item_number(line), False) if i not in cheap][:self.limits.rank_opens]
        picks = picks[:room * len(cart) if room else min(6, self.limits.cheaper_opens * max(1, len(cart)))]
        return (cheap, picks)

    def rank_open(self, ids: list[str], keep: int, where: str) -> list[str]:
        ids = [i for i in ids if i not in self.full]
        room = self.deep_room(False)
        if not ids or room <= 0:
            return []
        read = self.open_fact_pages(ids[:room], keep)
        self.trace.append({'kind': 'rank_open', 'where': where, 'ids': ids[:room], 'read': len(read), 'room': room})
        return read

    def rank_pool(self, number: int) -> list[str]:
        cap = self.budget if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) else None
        cart = set(self.cart_ids())
        pool = [i for i in self.named_ids(number) if i not in self.full and i not in cart and self.buyable(i) and (cap is None or (self.price_of(i) or 0) <= cap)]
        return self.open_order(self.drop_misfits(sorted(pool, key=self.price_rank), number), number)

    def row_needs(self, number: int) -> tuple[str, ...]:

        if 0:

            pass
        return tuple(sorted((need for n, need in self.needs_now() if n == number)))

    def row_verdict(self, ident: str, number: int) -> tuple[int, bool] | None:

        if 0:

            pass
        kept = self.row_verdicts.get(ident)
        return (kept[1], kept[2]) if kept and kept[0] == self.row_needs(number) else None

    @_soft(None)
    def judge_rows(self, ids: list[str], number: int) -> None:
        if not number or self.finished or self.clock() > self.scan_by() or (not self.judges()):
            return
        needs = self.row_needs(number)
        if not needs:
            return
        todo = [i for i in dict.fromkeys(ids) if i in self.rows and i not in self.full and (self.row_verdict(i, number) is None)][:self.limits.rows_judged]
        if not todo:
            return
        prompt = self.rows_prompt(number, todo)
        got = self.ask('rows', prompt)
        verdicts = _sxrow_verdicts(got)
        if verdicts is None:
            self.trace.append({'kind': 'rows_judged', 'item': number, 'rows': len(todo), 'got': 0})
            return
        self.keep_verdicts(todo, verdicts, needs, number)

    def rows_prompt(self, number, todo):
        item = [line for line in self.sx_ledger(sources=True, only={number}).split('\n') if line.startswith('- item') or line.startswith('- fit the request')]
        records = '\n'.join((f'{i}: ROW ' + _dump(_clip(self.rows.get(i), self.limits.rows_chars // 2))[:self.limits.rows_chars] for i in todo))
        prompt = ROWS + '\n\nTHE ITEM AND ITS REQUIREMENTS:\n' + '\n'.join(item) + '\n\nROWS:\n' + records
        return prompt

    def keep_verdicts(self, todo, verdicts, needs, number):

        if 0:

            pass
        met_ids, broken = ([], [])
        for ident in todo:
            met, breaks = verdicts.get(ident, (0, False))
            self.row_verdicts[ident] = (needs, met, breaks)
            if breaks:
                broken.append(ident)
            elif met:
                met_ids.append(ident)
        self.trace.append({'kind': 'rows_judged', 'item': number, 'rows': len(todo), 'got': len(todo), 'met': met_ids, 'breaks': broken})

    def open_order(self, ids: list[str], number: int, judge: bool=True) -> list[str]:

        if 0:

            pass
        ids = list(dict.fromkeys(ids))
        if not ids or not number:
            return ids
        if judge:
            self.judge_rows(ids, number)

        def tier(ident: str) -> tuple[int, int]:

            if 0:

                pass
            got = self.row_verdict(ident, number)
            return (0, -(got[0] if got and (not got[1]) else 0))
        return sorted(ids, key=tier)

    def row_mark(self, ident: str) -> str:

        if 0:

            pass
        number = self.item_number(ident)
        got = self.row_verdict(ident, number) if number else None
        if not got or got[1]:
            return ''
        return f' (its row shows {got[0]} of the requirements)' if got[0] else ''

    def rank_ids(self, numbers: list[int]) -> list[str]:

        if 0:

            pass
        pools = [self.rank_pool(n)[:self.limits.rank_opens] for n in numbers]
        return list(dict.fromkeys((pool[k] for k in range(self.limits.rank_opens) for pool in pools if k < len(pool))))

    def rank_unfit(self) -> list[str]:
        numbers = [n for n in range(1, len(self.items) + 1) if self.clause_fit(n) is None]
        mark = f'unfit#{self.version}#' + ','.join(map(str, numbers))
        if not numbers or mark in self.rank_marks or self.finished or (self.clock() > self.scan_by()) or (not self.can_open()):
            return []
        self.rank_marks.add(mark)
        return self.open_unfit_rows(numbers)

    def open_unfit_rows(self, numbers):
        room = self.deep_room(False, -self.limits.item_reserve * len(set(numbers) & set(self.unheld_items())))
        ids = self.rank_ids(numbers)
        if not ids or room <= 0:
            self.trace.append({'kind': 'rank_open', 'where': 'any', 'items': numbers, 'ids': [], 'read': 0, 'room': room})
            return []
        read = self.open_fact_pages(ids[:room], self.closing_keep())
        self.trace.append({'kind': 'rank_open', 'where': 'any', 'items': numbers, 'ids': ids[:room], 'read': len(read), 'room': room})
        return read

    def unstated_need(self, ident: str, number: int) -> str | None:
        block = _sxfact_block(self.full.get(ident) or {}) or {}
        pointed = {need for _, need in self.refs}
        for owner, need in self.needs_now():
            if owner != number or need in pointed or need in self.ref_values or (self.sx_price_limit(need) is not None):
                continue
            prop, _, value = need.partition(':')
            held = [str(v) for k, v in block.items() if _names(_spelled(prop), _spelled(k))]
            if not held or not prop.strip() or (not value.strip()):
                continue
            if re.search(LIMIT_WORDS, value, re.I):
                if re.search('\\b\\d', value) and (not any((re.search('\\b\\d', v) for v in held))):
                    return need
                continue
            ways = [w for w in re.split('\\s+or\\s+', value.strip(), flags=re.I) if w.strip()]
            if not ways or any((re.search(OPEN_NOT, w, re.I) for w in ways)):
                continue
            if all((self.clause_value(ident, prop, w) is False for w in ways)):
                return need
        return None

    def sx_near_need(self, ident: str, number: int) -> tuple[str, str] | None:
        sx_record = self.full.get(ident) or {}
        block = _sxfact_block(sx_record) or {}
        if not block:
            return None
        pointed = {need for _, need in self.refs}
        for owner, need in self.needs_now():
            if owner != number or need in pointed or need in self.ref_values or (self.sx_price_limit(need) is not None):
                continue
            prop, _, value = need.partition(':')
            prop, value = (prop.strip(), value.strip())
            if not prop or not value or re.search(NEAR_CONDITION, value, re.I) or re.search(POINTING, value, re.I) or re.search(NEAR_LINKED, value, re.I) or re.search(NEAR_NEGATED, value, re.I) or re.search(FIT_CODE, value):
                continue
            named = {k: str(v) for k, v in block.items() if _names(_spelled(prop), _spelled(k))}
            if value.lower() in NEAR_YES_NO:
                if not named and (not _near_holds(prop, _dump(sx_record))):
                    near = [f'{k}={v}' for k, v in block.items() if set(_near_words(prop)) & set(_near_words(k))]
                    return (need, '; '.join(near[:2]) or 'no attribute or text names it')
                continue
            if not named:
                continue
            limit = bool(re.search('\\d', value)) and bool(re.search(LIMIT_WORDS, value, re.I) or re.search(NEAR_TAIL, value, re.I) or (re.match(NEAR_HEAD, value, re.I) and value.lower().startswith('nothing')))
            plain = re.sub(NEAR_TAIL, '', re.sub(NEAR_HEAD, '', value, flags=re.I), flags=re.I).strip()
            if limit:
                if not any((re.search('\\b\\d', v) for v in named.values())):
                    return (need, '; '.join((f'{k}={v}' for k, v in list(named.items())[:2])))
                continue
            ways = [w for w in re.split('\\s+or\\s+', plain, flags=re.I) if w.strip()]
            if not ways or any((re.search(OPEN_NOT, w, re.I) and (not re.fullmatch('[\\w\\s.&/-]+', w)) for w in ways)):
                continue
            if not any((_near_holds(w, str(v)) for w in ways for v in block.values())):
                return (need, '; '.join((f'{k}={v}' for k, v in list(named.items())[:2])))
        return None

    def near_states(self, ident: str, need: str) -> bool:
        sx_record = self.full.get(ident) or {}
        block = _sxfact_block(sx_record) or {}
        if not block:
            return False
        prop, _, value = need.partition(':')
        prop, value = (prop.strip(), value.strip())
        named = {k: str(v) for k, v in block.items() if _names(_spelled(prop), _spelled(k))}
        if value.lower() in NEAR_YES_NO:
            return any((_near_holds(value, v) for v in named.values())) if named else _near_holds(prop, _dump(sx_record))
        return self.sx_value_stated(value, named, block)

    def sx_value_stated(self, value, named, block):
        if bool(re.search('\\d', value)) and bool(re.search(LIMIT_WORDS, value, re.I) or re.search(NEAR_TAIL, value, re.I) or value.lower().startswith('nothing')):
            return any((re.search('\\b\\d', v) and _sxnear_within(value, v) is not False for v in named.values()))
        plain = re.sub(NEAR_TAIL, '', re.sub(NEAR_HEAD, '', value, flags=re.I), flags=re.I).strip()
        ways = [w for w in re.split('\\s+or\\s+', plain, flags=re.I) if w.strip()]
        return any((_near_holds(w, str(v)) for w in ways for v in block.values()))

    def sx_near_stating(self, number: int, need: str, cart: list[str], room: float | None) -> list[str]:
        names: list[str] = []
        for i in sorted(self.named_ids(number), key=lambda i: self.price_of(i) or 0.0):
            price = self.price_of(i)
            if i in cart or i not in self.full or (not self.buyable(i)) or (price is None):
                continue
            if room is not None and price > room + 1e-09:
                continue
            if self.near_states(i, need) and self.sx_near_need(i, number) is None:
                names.append(f'{i} at {price:g}')
            if len(names) >= self.limits.near_names:
                break
        return names

    def near_open(self, number: int, need: str) -> list[str]:

        if 0:

            pass
        if self.finished or self.rushed() or (not self.can_open()):
            return []
        opened, pool = self.open_near_pool(number)
        self.trace.append({'kind': 'near_open', 'item': number, 'need': need, 'rows': len(pool), 'opened': opened, 'left': self.left()})
        return opened

    def open_near_pool(self, number):
        side = self.compare_room() if self.roles.get('compare') and self.compare_facts() is True else 1
        pool = self.rank_pool(number)[:self.limits.near_open_steps * max(1, side)]
        before = set(self.full)
        if pool:
            self.open_fact_pages(pool, self.closing_keep())
        opened = [i for i in pool if i in self.full and i not in before]
        return (opened, pool)

    def near_gap(self, ident: str) -> tuple[str, str] | None:
        number = self.item_number(ident) if ident in self.full else 0
        return self.sx_near_need(ident, number) if number else None

    def near_lines(self, lines: list[str], where: str) -> dict[str, str]:

        if 0:

            pass
        held = {i: gap[0] for i in lines for gap in [self.near_gap(i)] if gap}
        mark = where + '#' + ','.join(sorted(held))
        if held and mark not in self.near_seen:
            self.near_seen.add(mark)
            self.trace.append({'kind': 'near_filter', 'where': where, 'held': held})
        return held

    def near_guard(self) -> str:
        if len(self.near_held) >= self.limits.near_holds or self.finished or self.left() <= self.tail() + self.limits.hold_keep:
            return ''
        cart = self.cart_ids()
        capped = isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool))
        each = self.brief.get('budget_scope') == 'each'
        for line in cart:
            number = self.item_number(line)
            if not number or line not in self.full:
                continue
            gap = self.sx_near_need(line, number)
            if gap is None:
                continue
            need, says = gap
            mark = f'{self.version}#{line}#{need}'
            if mark in self.near_held:
                continue
            self.near_held.add(mark)
            names, opened = self.swap_names(line, number, cart, capped, each, need)
            self.trace.append({'kind': 'near_guard', 'line': line, 'item': number, 'need': need, 'says': says[:200], 'names': names})
            text = f'''Not checked out: the cart line {line}'s record does not state "{need}" in its own words; it says {says[:200]}. A different word, a neighbouring property or a bare "yes" under another key is another value, not this one.'''
            if opened:
                text += f' Aura opened {len(opened)} more listings of this shelf, cheapest first, to look for one that states it.'
            if names:
                return text + ' Listings already read whose own records state it: ' + ', '.join(names) + '. Swap the line for one of them that meets every other requirement, then check out.'
            return text + ' No listing read so far states it: search or open listings of this item whose records state it and swap the line for one that does; check out as it stands only if none can be found.'
        return ''

    def swap_names(self, line, number, cart, capped, each, need):
        qty = self.sx_held_units(line) or self.items[number - 1].qty
        rest = sum(((self.price_of(i) or 0.0) * (self.sx_held_units(i) or 0) for i in cart if i != line))
        room = None if not capped else self.budget if each else (self.budget - rest) / max(1, qty)
        names = self.sx_near_stating(number, need, cart, room)
        opened = [] if names else self.near_open(number, need)
        if opened:
            names = self.sx_near_stating(number, need, cart, room)
        return (names, opened)

    def rank_unstated(self) -> list[str]:
        if self.brief.get('pick') == 'cheapest' or self.finished or self.clock() > self.scan_by() or (not self.can_open()):
            return []
        needs, numbers = self.unstated_lines()
        if not numbers:
            return []
        return self.open_unstated(numbers, needs)

    def unstated_lines(self):
        numbers: list[int] = []
        needs: dict[str, str] = {}
        for line in self.cart_ids():
            number = self.item_number(line)
            mark = f'unstated#{self.version}#{number}'
            if not number or number in numbers or line not in self.full or (mark in self.rank_marks):
                continue
            need = self.unstated_need(line, number)
            if need is None or self.clause_fit(number) is not None:
                continue
            self.rank_marks.add(mark)
            numbers.append(number)
            needs[line] = need
        return (needs, numbers)

    def open_unstated(self, numbers, needs):
        room = self.deep_room(False)
        ids = self.rank_ids(numbers)
        read = self.open_fact_pages(ids[:room], self.closing_keep()) if ids and room > 0 else []
        self.trace.append({'kind': 'rank_open', 'where': 'unstated', 'items': numbers, 'lines': needs, 'ids': ids[:max(0, room)], 'read': len(read), 'room': room})
        if not read:
            return []
        return [f"Aura opened {len(read)} more listings of the same shelf (one step each) because a cart line's record does not state a requirement (" + '; '.join((f'{line}: "{need}"' for line, need in needs.items())) + '):'] + read + ['If one of them states every requirement of its item where the cart line does not, swap the line for it; otherwise check out again.']

    @_soft('')
    def below_cart(self, fresh: bool=False) -> str:
        cat_key = self.sx_category_key()
        cart = self.cart_ids()
        room = self.left() - self.closing_keep() if fresh else CHEAPER_SHOWN
        if fresh and (room < 1 or self.clock() > self.scan_by() or (not self.can_open())):
            return ''
        title = self.title_key() if fresh else None
        lines = []
        for line in cart:
            price = self.price_of(line)
            kind = self.row_kind(line, cat_key) if cat_key else ''
            if price is None or not kind:
                continue
            pool = self.underprice_pool(cart, cat_key, kind, price)
            pool.sort(key=lambda i: self.price_of(i) or 0.0)
            number = self.item_number(line)
            pool = [i for i in pool if self.phrase_fit(i, number) is not False]
            if not fresh:
                lines += [f'{i} at {self.price_of(i):g}' + self.row_mark(i) for i in self.open_order(pool, number, False)[:CHEAPER_SHOWN]]
                continue
            new = self.claims_below(pool, number)
            if new:
                shown = '; '.join((f'{i} at {self.price_of(i):g}' + self.row_name(i, title) + self.row_mark(i) for i in new[:room]))
                lines.append(f'{len(new)} listings cost less than the cart line {line} ({price:g}) and are not opened' + (f', the first {room} of them' if len(new) > room else '') + ': ' + shown)
        return self.below_words(fresh, lines)

    def claims_below(self, pool, number):

        if 0:

            pass
        new = [i for i in pool if i in self.claim_rows and i not in self.claim_told]
        cheap = new[:self.limits.rank_opens]
        self.rank_claims(new, number)
        new = self.open_order(cheap + [i for i in new if i not in cheap], number, False)
        return new

    def below_words(self, fresh, lines):

        if 0:

            pass
        if fresh:
            return 'Aura read further rows for this order, one step a page. ' + ' | '.join(lines) + '. Open those whose own text may meet every requirement (the pick is the cheapest listing that fits) and swap the cart line for one that does; a row whose text plainly does not fit needs no step. Then check out.' if lines else ''
        return 'Still unread and below a cart line: ' + ', '.join(lines) + '.' if lines else ''

    @_soft('')
    def claim_note(self) -> str:
        room = self.left() - self.closing_keep()
        if room < 1 or self.clock() > self.scan_by() or (not self.can_open()):
            return ''
        title = self.title_key()
        cap = self.budget if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) else None
        parts = []
        for number in self.unheld_items() or list(range(1, len(self.items) + 1)):
            new = self.unopened_claims(number, cap)
            if new:
                shown = '; '.join((self.priced(i) + self.row_name(i, title) + self.row_mark(i) for i in new[:room]))
                parts.append(f'{len(new)} more listings for {self.items[number - 1].name}, not opened' + (f', the first {room} of them' if len(new) > room else '') + ': ' + shown)
        return 'Aura read on the searches that still had unread rows, one step a page. ' + ' | '.join(parts) + '. Open those whose own text may meet the requirements and buy one that fits; end without a purchase only when none does, by sending the ending call again.' if parts else ''

    def unopened_claims(self, number, cap):
        new = [i for i in self.seen_order if i in self.claim_rows and i not in self.claim_told and (i not in self.full) and self.buyable(i) and (self.item_number(i) == number) and (self.phrase_fit(i, number) is not False) and (cap is None or (self.price_of(i) or 0) <= cap)]
        if self.brief.get('pick') == 'cheapest':
            new.sort(key=self.price_rank)
        self.rank_claims(new, number)
        new = self.open_order(new, number)
        return new

class SearchHunt:

    def _state(self) -> None:
        self._boot_searchhunt = 0
        self.hunts = 0
        self.scan_stem: dict[tuple[int, tuple[str, ...]], str] = {}
        self.scan_no_noun: set[int] = set()
        self.fit_scanned = False
        self.buy_scanned = False
        self.scan_mark = ''
        self.scan_tried: dict[int, set[str]] = {}
        self.changed_scanned: set[str] = set()
        self.dead_codes: set[str] = set()
        self.code_probed: set[str] = set()

    def change_cap(self, line: str, cover: _Cover, floor: float, above: float, room: int, half: int) -> int:

        if 0:

            pass
        number = self.item_number(line)
        size = cover.size or self.page_size(cover.tool)
        count = cover.count or 0
        if not number or not self.changed_item(number) or size <= 0 or (count <= 0):
            return half
        return self.cap_by_count(room, size, count, half, floor, above, line)

    def cap_by_count(self, room, size, count, half, floor, above, line):

        if 0:

            pass
        rows = max(1, room - 1) * size
        if rows >= count:
            return half
        lowered = max(int(floor) + 1, min(half, int(floor + (above - floor) * rows / count)))
        self.trace.append({'kind': 'change_cap', 'line': line, 'cap': above, 'count': count, 'rows': rows, 'limit': lowered, 'half': half})
        return lowered

    def scan_words(self, number: int) -> tuple[str, list[str]]:
        cat_key = self.sx_category_key()
        item = self.items[number - 1]
        title = self.title_key()
        sx_labels = [str(row.get(cat_key) or '') for row in self.rows.values() if self.owns(item, str(row.get(cat_key) or ''))] if cat_key else []
        names = self.names_of_item(title, cat_key, item)
        noun = self.noun_of_item(number, sx_labels, item)
        if not names:
            return (noun, [])
        return self.rare_words(names, item, noun)

    def names_of_item(self, title, cat_key, item):
        names = [str(row.get(title) or '') for row in self.rows.values() if title and cat_key and self.owns(item, str(row.get(cat_key) or ''))]
        for sx_record in self.full.values():
            if cat_key and self.owns(item, str(sx_record.get(cat_key) or '')):
                names.append(' '.join((str(v) for v in (_sxfact_block(sx_record) or {}).values() if isinstance(v, str) and len(v) <= SCAN_VALUE_CHARS)))
        return names

    def noun_of_item(self, number, sx_labels, item):
        sx_others = {w for n, other in enumerate(self.items, 1) if n != number for w in re.findall('[a-z]{4,}', ((other.shelf or '') + ' ' + other.name).lower())}
        label = max(sx_labels, key=sx_labels.count).lower() if sx_labels else (item.shelf or item.name).lower()
        nouns = [w for w in re.findall('[a-z]{4,}', label) if w not in sx_others]
        noun = '' if number in self.scan_no_noun else max(nouns, key=len) if nouns else ''
        return noun

    def rare_words(self, names, item, noun):
        counts: dict[str, int] = {}
        for name in names:
            for word in {w.lower() for w in re.findall("[A-Za-z][A-Za-z'-]{2,}", name)}:
                counts[word] = counts.get(word, 0) + 1
        own = _roots(item.shelf or '') | _roots(item.name)
        ceiling = max(2, int(len(names) * SCAN_COMMON))
        words = [w for w, n in counts.items() if 2 <= n <= ceiling and w != noun and _roots(w) and (not _roots(w) & own)]
        words.sort(key=lambda w: (-counts[w], w))
        return (noun, words)

    def query_limit(self, tool: str, field: str) -> int | None:

        if 0:

            pass
        spec = ((self.schemas.get(tool) or {}).get('properties') or {}).get(field) or {}
        limit = spec.get('maxLength') if isinstance(spec, dict) else None
        return limit if isinstance(limit, int) and (not isinstance(limit, bool)) and (limit > 0) else None

    def sx_fit_query(self, tool: str, field: str, parts: list[str], optional: list[str] | tuple[str, ...]=()) -> str:
        limit = self.query_limit(tool, field)
        parts = [p.strip() for p in parts if p and p.strip()]
        spare = [p for p in parts if p in [o.strip() for o in optional]]
        while limit is not None and len(' '.join(parts)) > limit:
            if not spare:
                return ''
            at = parts.index(spare.pop())
            parts = parts[:at] + parts[at + 1:]
        return ' '.join(parts)

    def cut_note(self, name: str, asked: Any, sent: Any) -> str:
        if not isinstance(asked, dict) or not isinstance(sent, dict):
            return ''
        notes = self.sx_cut_args(name, asked, sent)
        return '\n[Aura] ' + '; '.join(notes) + '.' if notes else ''

    def sx_cut_args(self, name, asked, sent):
        props = (self.schemas.get(name) or {}).get('properties') or {}
        notes = []
        for key, value in asked.items():
            now = sent.get(key)
            if isinstance(value, str) and isinstance(now, str) and (now != value) and value.startswith(now) and isinstance((props.get(key) or {}).get('maxLength'), int):
                notes.append(f"{key} takes at most {props[key]['maxLength']} characters, so this call ran with {now!r} (whole words kept); put the deciding words first and leave out the rest")
        return notes

    @_soft(None)
    @_part
    def probe_code(self, word: str) -> None:
        if 0:
            pass
        low = word.strip().lower()
        codes = [c.lower() for c in self.need_codes()]
        if low in self.code_probed or not any((low == c or _code_hit(low, c) or _code_hit(c, low) for c in codes)):
            return
        plan = self.value_template()
        if not plan or self.finished or len(self.code_probed) >= self.limits.code_probes or (self.left() <= self.tail() + self.limits.code_probe_keep):
            return
        return self.search_code_alone(plan, word, low)

    def search_code_alone(self, plan, word, low):
        tool, base, field = plan
        faults: list[str] = []
        args = _shape({**base, field: word.strip()}, self.schemas.get(tool), 'args', faults)
        if faults:
            return
        self.code_probed.add(low)
        reply = self.see(tool, args)
        if reply is None:
            return
        seen = reply.get('observation')
        rows = len(self.gather_records(seen))
        if not rows and (not _failed(seen)):
            self.dead_codes.add(low)
        self.trace.append({'kind': 'code_probe', 'word': word.strip(), 'rows': rows, 'dead': low in self.dead_codes})

    def touch_open_needs(self) -> None:
        for code in self.need_codes():
            self.probe_code(code)

    def wants_all(self, same: list[tuple[list[str], str]]) -> tuple[bool, int, str]:
        counts: dict[str, int] = {}
        for _, mark in same:
            seen = self.read_calls.get(mark)
            told = self.reported_count(self.read_args[mark][0], seen)
            if told is not None or self.empty_page(seen):
                counts[mark] = told or 0
        fewer, more, read = self.every_word_proof(same, counts)
        if more or not (fewer or read):
            return (False, 0, '')
        return (True, read, fewer or 'every row of its searches of several words holds each of the words')

    def every_word_proof(self, same, counts):
        fewer = more = ''
        for words, mark in same:
            for other, broad in same:
                if mark in counts and broad in counts and (set(other) < set(words)):
                    if counts[mark] < counts[broad]:
                        fewer = fewer or f'''"{' '.join(other)}" matched {counts[broad]} and "{' '.join(words)}" {counts[mark]}'''
                    elif counts[mark] > counts[broad]:
                        more = 'more'
        fold = lambda word: word[:-1] if len(word) > 3 and word.endswith('s') else word
        read = 0
        for words, mark in same:
            rows = [i for i, _ in self.gather_records(self.read_calls.get(mark))]
            if len(words) >= 2 and rows and all(({fold(w) for w in _text_words(' '.join(words))} <= {fold(w) for w in _text_words(_dump(self.rows.get(i) or {}))} for i in rows)):
                read = max(read, len(words))
        return (fewer, more, read)

    @_soft('')
    def sx_maker_misuse(self, name: str, args: dict[str, Any]) -> str:
        if name == self.roles.get('search'):
            return ''
        makers: set[str] = set()
        sellers: set[str] = set()
        for row in self.rows.values():
            for key, value in row.items():
                if not isinstance(value, str) or not value.strip():
                    continue
                if re.search(MAKER_KEY, str(key)):
                    makers.add(value.strip().lower())
                elif re.search(SELLER_KEY, str(key)):
                    sellers.add(value.strip().lower())
        return self.refuse_seller_as_maker(args, sellers, makers, name)

    def refuse_seller_as_maker(self, args, sellers, makers, name):

        if 0:

            pass
        for key, value in args.items():
            if isinstance(value, str) and re.search(MAKER_KEY, str(key)) and (value.strip().lower() in sellers - makers):
                self.trace.append({'kind': 'maker_refused', 'tool': name, 'arg': key, 'value': value[:40]})
                return f'''Not run (no step used): "{value}" is a shop that sells listings (a seller on the rows), and the argument {key} filters by maker or brand, which no row shows as "{value}"; such a filter lists none of that shop's listings. Search the shop's name with the search tool instead.'''
        return ''

    @_soft('')
    def known_result(self, name: str, args: dict[str, Any]) -> str:
        seen = self.cached_page(name, args)
        mark = self.call_mark(name, args)
        if seen is not None:
            at, note = self.sx_read_before_note(mark, name, args)
            self.trace.append({'kind': 'known_result', 'step': at})
            return f'Not run (no step used): this same search was read at step {at} and nothing has changed since. It showed:\n' + self.show(seen) + self.held_pages(name, args, seen) + note
        plan = self.value_template()
        field = plan[2] if plan and plan[0] == name else None
        text = args.get(field) if field else None
        if not isinstance(text, str) or not text.split():
            return ''
        empty, same, words = self.same_searches(text, name, args, field)
        if not empty:
            return ''
        return self.empty_narrower(same, empty, words)

    def sx_read_before_note(self, mark, name, args):
        at = self.read_at[mark][1]
        turn = (self.shapes.get(name) or {}).get('next_arg') or self.page_args.get(name)
        key = self.call_mark(name, {k: v for k, v in args.items() if k != turn})
        cover = next((c for c in self.sx_coverage() if c.mark == key), None)
        note = ''
        if cover is not None and cover.count is not None:
            note = f'\n[Aura] rows read of this search: {cover.sx_known} of {cover.count}' + (f'; its first unread page: {_dump(cover.next)}' if cover.next is not None else '') + '.'
        return (at, note)

    def same_searches(self, text, name, args, field):
        words = text.lower().split()
        rest = self.call_mark(name, {k: v for k, v in args.items() if k != field})
        same = [(a[field].lower().split(), m) for m, (tool, a) in self.read_args.items() if tool == name and isinstance(a.get(field), str) and a[field].split() and (self.read_at.get(m, (None, 0))[0] == self.version) and (self.call_mark(name, {k: v for k, v in a.items() if k != field}) == rest)]
        empty = [(other, m) for other, m in same if other != words and self.empty_page(self.read_calls.get(m))]
        return (empty, same, words)

    def empty_narrower(self, same, empty, words):
        every, read, proof = self.wants_all(same)
        shown = [max(map(len, other)) for other, m in same if self.gather_records(self.read_calls.get(m))]
        for other, m in empty if every and shown else []:
            if max(map(len, other)) < min(shown):
                continue
            if words[:len(other)] == other or (len(other) <= read and len(words) <= read and (set(other) <= set(words))):
                self.trace.append({'kind': 'known_result', 'step': self.read_at[m][1], 'empty': ' '.join(other)})
                return f'''Not run (no step used): this store's search shows only rows that hold every word ({proof}), and "{' '.join(other)}" showed no row at step {self.read_at[m][1]}, so the same words with more added can show none either. Search with fewer or other words.'''
        return ''

    @_soft(None)
    def strip_dead(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str] | None:
        plan = self.value_template()
        text = args.get(plan[2]) if plan and plan[0] == name else None
        if not isinstance(text, str):
            return None
        gone, rest = self.sx_dead_words(text)
        if not gone or not rest:
            return None
        note = f"\n[Aura] Left {', '.join(dict.fromkeys(gone))} out of this search: the store's search does not read it (a search for it alone shows no row), and with it the rows only come in another order. Keep it out of searches; each listing's own text says what it fits, so read that on the rows."
        return ({**args, plan[2]: ' '.join(rest)}, note)

    def sx_dead_words(self, text):
        bare = lambda word: word.strip('.,;:()[]')
        words = text.split()
        named = [w for w in words if re.fullmatch(FIT_CODE, bare(w), re.I)]
        for word in named:
            self.probe_code(bare(word))
        gone = [w for w in named if bare(w).lower() in self.dead_codes]
        rest = [w for w in words if w not in gone and (not re.match(CODE_FRAME, w.lower().strip('.,;:')))]
        return (gone, rest)

    @_soft(0)
    def seen_prefix(self, tool: str, field: str, stem: str, word: str) -> int:
        title = self.title_key()
        low = word.lower()
        return sum((1 for i in self.rows_by_query(tool, field, stem) if title and low in {w.lower() for w in re.findall("[A-Za-z][A-Za-z'-]{2,}", str((self.rows.get(i) or {}).get(title) or ''))}))

    def scan_by(self) -> float:
        return self.limits.scan_after_refusal if self.refused_at >= 0 else self.limits.scan_by

    @_soft('')
    def scan_cheaper(self) -> str:
        cart = self.cart_ids()
        mark = self.state_mark() + _dump(sorted(((i, self.price_of(i)) for i in cart), key=str))
        changed = [n for n in range(1, len(self.items) + 1) if self.changed_item(n) and self.change_key(n) not in self.changed_scanned]
        if self.brief.get('pick') != 'cheapest' or (self.hunts >= self.limits.scan_rounds + (1 if self.refused_at >= 0 else 0) and (not changed)) or self.scan_mark == mark:
            return ''
        plan = self.value_template()
        if not plan or not self.price_key or self.clock() > self.scan_by():
            return ''
        tool, base, field = plan
        room = min(self.limits.scan_steps, self.left() - self.tail() - self.limits.scan_keep - 2 * len(self.items))
        numbers = list(range(1, len(self.items) + 1))
        if (room < 3 or self.hunts >= self.limits.scan_rounds + (1 if self.refused_at >= 0 else 0)) and changed:
            room, numbers = (self.change_room(), changed)
            self.trace.append({'kind': 'change_room', 'items': changed, 'room': room, 'left': self.left()})
            if room < 1:
                return ''
        elif room < 3:
            return ''
        self.changed_scanned.update((self.change_key(n) for n in changed))
        self.touch_open_needs()
        self.hunts += 1
        self.scan_mark = mark
        return self.run_scans(room, numbers, tool, base, field, cart)

    def run_scans(self, room, numbers, tool, base, field, cart):
        share = max(3, room // max(1, len(numbers)))
        spent = fresh_total = 0
        for number in numbers:
            if spent >= room or self.finished:
                break
            used, gained = self.scan_item(number, tool, base, field, min(share, room - spent))
            spent += used
            fresh_total += gained
        self.trace.append({'kind': 'scan_pass', 'steps': spent, 'new_rows': fresh_total, 'cart': cart})
        if spent:
            self.wider_held = True
        return f'Aura ran {spent} more searches for the lowest price, one step each, and they showed {fresh_total} more rows.' if spent else ''

    def changed_item(self, number: int) -> bool:

        if 0:

            pass
        return bool(self.items[number - 1].dropped)

    def change_key(self, number: int) -> str:

        if 0:

            pass
        return f'{number}#' + '|'.join(sorted(self.items[number - 1].dropped))

    def change_room(self) -> int:
        return max(0, min(self.limits.scan_steps, self.left() - self.closing_keep() - self.limits.open_keep))

    def scan_open(self, scan_job: _ScanJob) -> bool:
        return scan_job.spent < scan_job.room and (not scan_job.refused) and (not self.finished) and (self.clock() <= self.scan_by() + self.limits.scan_grace)

    @_part
    def paged_read(self, scan_job: _ScanJob, query: str, whole: int | None=None, pages: int=0, holds: bool=True, deep: bool=False, start: int=0, dry_stop: int=0) -> bool:
        args, faults, low, whole = self.build_query_call(whole, query, scan_job)
        if faults or scan_job.spent >= scan_job.room or self.finished:
            return False
        scan_job.issued = True
        valued = self.query_holds_values(holds, scan_job, low)
        jump = self.page_value(scan_job.tool, start) if start else None
        if jump:
            args = _shape({**args, jump[0]: jump[1]}, self.schemas.get(scan_job.tool), 'args', faults)
            if faults:
                return False
        found = False
        walked: set[str] = set()
        nexts: list[Any] = []
        dry = fresh = 0
        while args and (not self.finished) and (self.clock() <= self.scan_by() + self.limits.scan_grace):
            mark = self.call_mark(scan_job.tool, args)
            if mark in walked or (pages and len(walked) >= pages):
                break
            walked.add(mark)
            if mark in self.read_calls:
                seen, new = (self.read_calls[mark], self.limits.scan_page_new)
            elif scan_job.spent >= scan_job.room:
                break
            else:
                before = self.rows_of_item(scan_job.number)
                reply = self.act(scan_job.tool, args)
                scan_job.spent += 1
                fresh += 1
                if reply is None:
                    break
                seen = reply.get('observation')
                self.observe(scan_job.tool, seen)
                new = self.rows_of_item(scan_job.number) - before
                scan_job.gained += new
                if jump and len(walked) == 1 and _failed(seen):
                    self.jump_bad.add(scan_job.tool)
                    self.trace.append({'kind': 'jump_refused', 'tool': scan_job.tool})
                    break
            found, page = self.tally_page_rows(seen, found, valued, scan_job)
            if not page:
                break
            scan_job.counts.setdefault(low, page[0])
            dry = dry + 1 if new == 0 else 0
            if page[3] is None:
                break
            if not jump:
                nexts.append(page[3])
                self.remember_page_step(scan_job.tool, page[2], nexts, page[1])
            if dry_stop and dry >= dry_stop + (0 if jump else start):
                break
            if fresh >= self.limits.stem_pages if deep else new < min(self.limits.scan_page_new, max(1, page[1])) and page[0] > whole:
                break
            args = self.next_page(scan_job.tool, args, seen)
        return found

    def build_query_call(self, whole, query, scan_job):
        if whole is None:
            whole = self.limits.scan_whole
        low = query.lower()
        scan_job.tried.add(low)
        scan_job.issued = False
        faults: list[str] = []
        args = _shape({**scan_job.base, scan_job.field: query}, self.schemas.get(scan_job.tool), 'args', faults)
        scan_job.refused = scan_job.refused or bool(faults)
        return (args, faults, low, whole)

    def query_holds_values(self, holds, scan_job, low):
        valued = holds and bool(scan_job.values) and all((any((form.lower() in low for form in [value] + scan_job.forms.get(value, []))) for value in scan_job.values))
        return valued

    def tally_page_rows(self, seen, found, valued, scan_job):
        rows = self.gather_records(seen)
        found = found or bool(rows)
        if valued:
            self.value_rows.update((i for i, _ in rows))
        page = self.paging(scan_job.tool, seen)
        return (found, page)

    def scan_item(self, number: int, tool: str, base: dict[str, Any], field: str, room: int) -> tuple[int, int]:
        scan_job = _ScanJob(number, tool, base, field, room, [value for value, _ in self.sx_value_words(number)], self.value_forms(number), self.scan_tried.setdefault(number, set()))
        if self.store_mode == 'single':
            self.scan_single_words(number, scan_job)
            return (scan_job.spent, scan_job.gained)
        if scan_job.values and self.changed_item(number):
            self.revise_reads(scan_job)
        noun, _ = self.scan_words(number)
        if not scan_job.values and noun and self.changed_item(number):
            if self.scan_open(scan_job):
                self.paged_read(scan_job, noun, holds=False, deep=True)
            self.trace.append({'kind': 'changed_scan', 'item': number, 'steps': scan_job.spent, 'new_rows': scan_job.gained, 'store': self.store_mode})
            return (scan_job.spent, scan_job.gained)
        main = self.scan_main(scan_job, noun)
        if main is not None:
            self.scan_from_stem(main, tool, field, scan_job)
        return (scan_job.spent, scan_job.gained)

    def scan_single_words(self, number, scan_job):
        words = self.single_words(number)
        bare = not words and self.changed_item(number)
        for word in words or ([self.scan_words(number)[0]] if bare else []):
            if not self.scan_open(scan_job):
                break
            if word and word.lower() not in scan_job.tried:
                self.paged_read(scan_job, word, holds=False, deep=bare)
        if bare:
            self.trace.append({'kind': 'changed_scan', 'item': number, 'steps': scan_job.spent, 'new_rows': scan_job.gained})

    def scan_from_stem(self, main, tool, field, scan_job):
        stem, noun = main
        alone = [q for q in dict.fromkeys((self.sx_fit_query(tool, field, [value, noun], [noun]) for value in (scan_job.values if len(scan_job.values) >= 2 else []))) if q and q.lower() not in scan_job.tried]
        self.hunt_spellings(scan_job, stem, noun, alone)
        self.hunt_values(scan_job, alone)
        self.hunt_by_words(scan_job, stem, noun)

    def revise_reads(self, scan_job: _ScanJob) -> None:
        words = {w.lower() for w in self.wanted_words(scan_job.number)}
        if not words:
            return
        covers = []
        for cover in self.sx_coverage():
            query = cover.args.get(scan_job.field)
            if cover.tool != scan_job.tool or cover.next is None or cover.unread() <= 0 or (not isinstance(query, str)):
                continue
            if set(cover.args) != set(scan_job.base) | {scan_job.field} or any((cover.args.get(k) != v for k, v in scan_job.base.items())):
                continue
            if words <= _text_words(query):
                covers.append(cover)
        covers.sort(key=lambda c: (c.unread(), c.step))
        self.read_covers_on(scan_job, covers)

    def read_covers_on(self, scan_job, covers):
        before = scan_job.spent
        for cover in covers[:self.limits.revise_reads]:
            if not self.scan_open(scan_job):
                break
            self.paged_read(scan_job, cover.args[scan_job.field], deep=True)
        if covers:
            self.trace.append({'kind': 'revise_reads', 'item': scan_job.number, 'queries': [c.args[scan_job.field] for c in covers[:self.limits.revise_reads]], 'steps': scan_job.spent - before})

    def scan_main(self, scan_job: _ScanJob, noun: str) -> tuple[str, str] | None:
        key = (scan_job.number, tuple(scan_job.values))
        stem = self.scan_stem.get(key)
        if stem is not None:
            if stem:
                self.paged_read(scan_job, stem, deep=True)
            return (stem, noun)
        return self.find_stem(scan_job, noun, key)

    def find_stem(self, scan_job, noun, key):
        values = scan_job.values
        fit = lambda parts, optional: self.sx_fit_query(scan_job.tool, scan_job.field, parts, optional)
        tries = ([fit(values + [noun], values + [noun]), fit(values, values[1:])] if values else []) + ([fit(values[:-1] + [noun], values[:-1] + [noun])] if len(values) >= 2 else []) + ([noun] if noun else [])
        stem = ''
        for query in [q for q in dict.fromkeys(tries) if q]:
            if self.paged_read(scan_job, query, deep=True):
                stem = query
                break
            if not scan_job.issued:
                return None
            if query == noun:
                self.scan_no_noun.add(scan_job.number)
                noun = ''
        self.scan_stem[key] = stem
        return (stem, noun)

    def hunt_spellings(self, scan_job: _ScanJob, stem: str, noun: str, alone: list[str]) -> None:
        values, forms = (scan_job.values, scan_job.forms)
        tail = [noun] if noun and (not stem or noun.lower() in stem.lower().split()) else []
        fit = lambda parts: self.sx_fit_query(scan_job.tool, scan_job.field, parts + tail, tail)
        loose, sx_spelled = self.spelled_queries(fit, values, forms, scan_job)
        skip = {q.lower() for q in alone}
        for query, holds in [(q, True) for q in list(dict.fromkeys((q for q in sx_spelled if q)))[:self.limits.scan_forms]] + [(q, False) for q in dict.fromkeys((q for q in loose if q))]:
            if not self.scan_open(scan_job):
                break
            if query.lower() not in scan_job.tried and query.lower() not in skip:
                self.paged_read(scan_job, query, holds=holds)

    def spelled_queries(self, fit, values, forms, scan_job):
        sx_spelled = [fit(values[:at] + [form] + values[at + 1:]) for at, value in enumerate(values) for form in forms.get(value, [])]
        floors = self.floor_values(scan_job.number)
        rest = [v for v in values if v not in floors]
        loose = [fit([(forms.get(v) or [v])[0] for v in rest]), fit(rest)] if rest and len(rest) < len(values) else []
        return (loose, sx_spelled)

    def hunt_values(self, scan_job: _ScanJob, alone: list[str]) -> None:
        for first_page in (True, False):
            for query in alone if first_page else sorted(alone, key=lambda q: scan_job.counts.get(q.lower(), 0)):
                if not self.scan_open(scan_job):
                    break
                if first_page or scan_job.counts.get(query.lower()) is not None or query.lower() not in scan_job.tried:
                    self.paged_read(scan_job, query, self.limits.enum_rows, pages=1 if first_page else 0)

    def hunt_by_words(self, scan_job: _ScanJob, stem: str, noun: str) -> None:
        tool, field = (scan_job.tool, scan_job.field)
        parts = list(scan_job.values) + ([noun] if noun and noun.lower() in stem.lower().split() else [])
        self.count_probe(scan_job, stem, noun, parts)
        barren = 0
        while barren < self.limits.word_idle and self.scan_open(scan_job):
            words = [w for w in self.scan_words(scan_job.number)[1] if f'{w} {stem}'.strip().lower() not in scan_job.tried and w not in stem.lower().split()]
            if not words:
                break
            query = self.sx_fit_query(tool, field, [words[0]] + parts, [p for p in parts if p != noun] + [p for p in parts if p == noun]) if parts else words[0]
            sx_known = not query or query.lower() in scan_job.tried
            scan_job.tried.add(f'{words[0]} {stem}'.strip().lower())
            if sx_known:
                continue
            before = scan_job.gained
            lead, size = self.lead_pages(tool, stem, field, words, query, scan_job)
            self.paged_read(scan_job, query, deep=True, dry_stop=self.limits.word_dry if size else 0, start=lead)
            barren = 0 if scan_job.gained > before else barren + 1

    def lead_pages(self, tool, stem, field, words, query, scan_job):
        size = self.page_size(tool)
        again = self.seen_prefix(tool, field, stem, words[0]) if size and stem else 0
        again = 0 if any((v.lower() not in stem.lower() and v.lower() in query.lower() for v in scan_job.values)) else again
        lead = min((again - 1) // size, max(0, -(-len(self.rows_by_query(tool, field, stem)) // size) - 1)) if again > 0 else 0
        return (lead, size)

    @_soft(None)
    def count_probe(self, scan_job: _ScanJob, stem: str, noun: str, parts: list[str]) -> None:
        reach = self.order_reach
        count = scan_job.counts.get(stem.lower()) if stem else None
        if not self.id_ordered() or not reach or count is None or (count <= reach):
            return
        title = self.title_key()
        if not title:
            return
        item = self.items[scan_job.number - 1]
        fit = self.rows_known_to_fit(scan_job)
        words_of = lambda i: {w.lower() for w in re.findall("[A-Za-z][A-Za-z'-]{2,}", str((self.rows.get(i) or self.full.get(i) or {}).get(title) or ''))}
        have = set(stem.lower().split()) | {w for p in parts for w in p.lower().split()}
        own = _roots(item.shelf or '') | _roots(item.name)
        tally: dict[str, int] = {}
        for ident in fit:
            for word in words_of(ident):
                if word not in have and _roots(word) and (not _roots(word) & own):
                    tally[word] = tally.get(word, 0) + 1
        listed = self.rows_by_query(scan_job.tool, scan_job.field, stem)
        common = {w: sum((1 for i in listed if w in words_of(i))) for w in tally}
        ranked = [w for w in sorted(tally, key=lambda w: (-tally[w], common[w], w)) if not listed or common[w] < len(listed)]
        self.probe_counts(ranked, scan_job, parts, reach, stem, count, fit)

    def rows_known_to_fit(self, scan_job):
        cart = set(self.cart_ids())
        tokens = [set(_value_tokens(v)) for v in scan_job.values]
        text = lambda i: _text_words(_dump(self.full.get(i) or self.rows.get(i) or {}))
        fit = [i for i in self.item_ids(scan_job.number) if (i in cart or (i in self.full and all((t <= text(i) for t in tokens if t)))) and self.phrase_fit(i, scan_job.number) is not False]
        return fit

    def probe_counts(self, ranked, scan_job, parts, reach, stem, count, fit):
        probes = 0
        for word in ranked:
            if probes >= self.limits.count_probes or not self.scan_open(scan_job):
                break
            query = self.sx_fit_query(scan_job.tool, scan_job.field, [word] + parts, parts) if parts else word
            if not query or query.lower() in scan_job.tried:
                continue
            probes += 1
            self.paged_read(scan_job, query, pages=1)
            got = scan_job.counts.get(query.lower())
            fits = got is not None and 0 < got <= reach
            self.trace.append({'kind': 'count_probe', 'item': scan_job.number, 'stem': stem, 'count': count, 'reach': reach, 'query': query, 'got': got, 'fits': fits, 'rows': len(fit)})
            if fits:
                self.paged_read(scan_job, query, pages=self.limits.count_pages, deep=True)
                break

    @_soft('')
    def scan_at_checkout(self, why: str) -> str:
        if self.buy_scanned or self.finished or self.rushed() or (self.left() <= self.closing_keep() + self.limits.scan_keep):
            return ''
        read = self.scan_anew(why)
        if not read:
            return ''
        return '\nAura searched further for listings that fit and opened these (their attributes):\n' + '\n'.join(read)

    def scan_anew(self, why):
        self.buy_scanned = True
        was, self.fit_scanned = (self.fit_scanned, False)
        had, rows = (set(self.full), set(self.rows))
        read = self.scan_fits()
        self.fit_scanned = was
        opened = [i for i in self.full if i not in had]
        self.trace.append({'kind': 'checkout_scan', 'why': why, 'opened': opened, 'rows': len(set(self.rows) - rows), 'left': self.left()})
        return read

    @_soft(list)
    @_part
    def scan_fits(self) -> list[str]:
        if self.fit_scanned or self.clock() > self.limits.scan_by:
            return []
        plan = self.value_template()
        if not plan:
            return []
        tool, base, field = plan
        keep = self.tail() + len(self.items) + 1
        spare = self.left() - keep
        if spare < 3:
            return []
        self.fit_scanned = True
        self.touch_open_needs()
        cat_key, numbers, wanted = self.items_to_scan()
        paged = self.count_unread_pages(numbers, self.scan_read_room(), False)
        room = min(self.limits.scan_steps, self.left() - self.tail() - self.limits.scan_keep)
        fit = lambda parts, optional=(): self.sx_fit_query(tool, field, parts, optional)
        spent = 0
        for number in numbers if room >= 3 else []:
            alone, tries = self.compile_fit_queries(number, fit)
            share = max(2, room // max(1, len(numbers)))
            used = 0
            for query in [q for q in dict.fromkeys(tries) if q]:
                if spent >= room or used >= share or self.finished or (self.clock() > self.limits.scan_by + self.limits.scan_grace):
                    break
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                if faults:
                    continue
                seen = self.cached_page(tool, args)
                if seen is None:
                    reply = self.see(tool, args)
                    spent += 1
                    used += 1
                    if reply is None:
                        return []
                    seen = reply.get('observation')
                if query in alone:
                    more, alive = self.sx_read_on(tool, args, seen, lambda n: spent + n < room and used + n < share + self.limits.fit_deep, self.limits.fit_deep - 1)
                    spent += more
                    used += more
                    if not alive:
                        return []
        return self.open_top_rows(numbers, cat_key, wanted, keep, paged, spent)

    def items_to_scan(self):
        cat_key = self.sx_category_key()
        held = [str((self.rows.get(i) or {}).get(cat_key) or '') for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0] if cat_key else []
        numbers = [n for n, item in enumerate(self.items, 1) if not any((self.owns(item, label) for label in held))] or list(range(1, len(self.items) + 1))
        wanted = {number: {w for value, _ in self.sx_value_words(number) for w in _value_tokens(value)} for number in numbers}
        return (cat_key, numbers, wanted)

    def compile_fit_queries(self, number, fit):
        values = [value for value, _ in self.sx_value_words(number)]
        noun, words = self.scan_words(number)
        alone = [fit([value, noun], [noun] if noun else []) for value in values]
        tries = [fit([family, value, noun], [value, noun] if noun else [value]) for family in self.series_for(number, self.exist_series(number)) for value in values[:1] or ['']]
        split = self.limits.scan_fit_words * (self.limits.narrow_words if self.narrow_item(number) else 1)
        tries += alone + [fit([value]) for value in values if noun] + [fit([word, noun], [word]) for word in words[:split]] + ([noun] if noun else [])
        if self.store_mode == 'single':
            alone = self.single_words(number)
            tries = alone + [word for word in words[:self.limits.scan_fit_words] if word not in alone] + ([noun] if noun else [])
        if noun and (not [q for q in alone if q]):
            alone = [noun]
        return (alone, tries)

    def open_top_rows(self, numbers, cat_key, wanted, keep, paged, spent):
        picks: list[str] = []
        for number in numbers:
            item = self.items[number - 1]
            pool = [i for i in self.seen_order if i not in self.full and self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or '')))]
            cap = self.budget if isinstance(self.budget, (int, float)) else None
            pool = [i for i in pool if cap is None or (self.price_of(i) or 0) <= cap]
            words = wanted.get(number) or set()
            pool.sort(key=lambda i: (-len(words & _text_words(_dump(self.rows.get(i) or {}))), self.price_rank(i)))
            hits = self.value_hits()
            if hits:
                pool.sort(key=lambda i: -hits.get(i, 0))
            picks += self.drop_misfits(pool, number)[:self.limits.scan_fit_opens]
        read: list[str] = []
        for start in range(0, len(picks), self.limits.scan_fit_opens):
            if self.clock() > self.limits.scan_by + self.limits.scan_grace:
                break
            read += self.open_fact_pages(picks[start:start + self.limits.scan_fit_opens], keep)
        self.trace.append({'kind': 'scan_fits', 'pages': paged, 'searches': spent, 'opened': len(read)})
        return read

    @_soft(False)
    def names_code(self, args: dict[str, Any]) -> bool:
        said = {c for v in args.values() if isinstance(v, str) for c in _codes(v)}
        if not said:
            return False
        sx_known: set[str] = set()
        for mark in self.fit_index()['marks'].values():
            sx_known.update(mark.get('codes') or [])
            sx_known.update(mark.get('works') or [])
        return bool(said & sx_known)

class SearchOpening:

    def _state(self) -> None:
        self._boot_searchopening = 0
        pass

    @_soft('')
    @_part
    def last_page_first(self, name: str, args: dict[str, Any], observation: Any) -> str:
        if name in self.page_args or not isinstance(observation, dict):
            return ''
        numeric, props = self.page_number_args(name, args)
        if len(numeric) != 1 or self.left() <= self.tail() + self.limits.last_page_keep:
            return ''
        shape = self.parse_shape(name, observation)
        if not shape or not shape.get('count') or shape.get('next') is None or (observation.get(shape['next']) is not None):
            return ''
        rows = observation.get(shape['rows'])
        count = observation.get(shape['count'])
        if not isinstance(rows, list) or not isinstance(count, int) or count <= len(rows):
            return ''
        return self.reread_first_page(numeric, props, args, name, shape, rows, observation)

    def page_number_args(self, name, args):

        if 0:

            pass
        props = (self.schemas.get(name) or {}).get('properties') or {}
        numeric = [k for k, v in args.items() if isinstance(v, int) and (not isinstance(v, bool)) and (k in props) and (v > (props[k].get('minimum') if isinstance(props[k].get('minimum'), int) else 1))]
        return (numeric, props)

    def reread_first_page(self, numeric, props, args, name, shape, rows, observation):
        key = numeric[0]
        low = props[key].get('minimum') if isinstance(props[key].get('minimum'), int) else 1
        faults: list[str] = []
        call = _shape({**args, key: low}, self.schemas.get(name), 'args', faults)
        if faults:
            return ''
        reply = self.see(name, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        new = seen.get(shape['rows']) if isinstance(seen, dict) else None
        if not isinstance(new, list) or len(new) < len(rows) or {i for i, _ in self.gather_records(seen)} & {i for i, _ in self.gather_records(observation)}:
            return ''
        self.page_args[name] = key
        self.trace.append({'kind': 'page_arg', 'tool': name, 'arg': key})
        return f'\n[Aura] {key} is the page number of this search: the call above showed its last page. Page {low} of the same search:\n' + self.show(seen)

    def sx_first_look(self, name: str, args: dict[str, Any], fresh: bool) -> dict[str, Any]:
        key = self.page_args.get(name)
        if not key or not fresh or (not isinstance(args.get(key), int)):
            return args
        props = (self.schemas.get(name) or {}).get('properties') or {}
        low = props.get(key, {}).get('minimum') if isinstance(props.get(key, {}).get('minimum'), int) else 1
        return {**args, key: low}

    @_soft('')
    @_part
    def shorter_search(self, name: str, args: dict[str, Any], observation: Any) -> str:
        plan = self.value_template()
        if not plan or plan[0] != name or self.left() <= self.tail() + self.limits.short_keep or self.finished or (not isinstance(observation, dict)):
            return ''
        field = plan[2]
        text = args.get(field)
        if not isinstance(text, str) or self.gather_records(observation) or len(text.split()) < 3:
            return ''
        for value in observation.values():
            if isinstance(value, (list, str)) and value or (isinstance(value, (int, float)) and (not isinstance(value, bool)) and (value > 0)):
                return ''
        short = ' '.join([w for w in text.split() if not _codes(w)][:2])
        if not short:
            return ''
        return self.search_shortened(field, args, short, name, text)

    def search_shortened(self, field, args, short, name, text):
        faults: list[str] = []
        call = _shape({k: v for k, v in {**args, field: short}.items() if isinstance(v, bool) or not isinstance(v, int)}, self.schemas.get(name), 'args', faults)
        if faults:
            return ''
        seen = self.cached_page(name, call)
        if seen is not None:
            self.trace.append({'kind': 'shorter', 'from': text, 'to': short, 'rows': len(self.gather_records(seen)), 'known': True})
            return f'\n[Aura] Nothing has all those words; the same search with {short!r} was read before (no step used) and showed:\n' + self.show(seen)
        reply = self.see(name, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.trace.append({'kind': 'shorter', 'from': text, 'to': short, 'rows': len(self.gather_records(seen))})
        return f'\n[Aura] Nothing has all those words; the same search with {short!r} shows:\n' + self.show(seen)

    @_soft('')
    @_part
    def opening_moves(self) -> str:
        plan = self.value_template()
        if not plan or self.max_steps < self.limits.open_min_steps or len(self.items) < OPEN_ITEMS:
            return ''
        tool, base, field = plan
        self.env.gap = self.limits.open_gap
        self.touch_open_needs()
        shown: list[str] = []
        stop_at = self.step + self.left() - self.tail() - self.msgs_free() - self.limits.open_later * len(self.items) - self.limits.scan_keep // 2
        for number in self.parts_order():
            item = self.items[number - 1]
            shown += self.sx_parts_note(number)
            edge_seen: tuple[dict[str, Any], Any] | None = None
            edges, noun, tries, wanted = self.sx_opening_queries(item, tool, field)
            if self.store_mode == 'single':
                moved = self.single_moves(number, tool, base, field, stop_at, wanted)
                self.stated_read.add(number)
                shown += moved
                tries = [] if self.rows_of_item(number) else [noun]
            for query in tries:
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                if faults or self.finished or self.step >= stop_at:
                    break
                reply = self.see(tool, args)
                if reply is None:
                    return '\n'.join(shown)
                seen = reply.get('observation')
                if self.store_mode is None:
                    self.judge_store(tool, args, seen)
                    if self.store_mode == 'single':
                        shown.append(f'{query}: ' + self.show(seen))
                        shown += self.single_moves(number, tool, base, field, stop_at, wanted)
                        self.stated_read.add(number)
                        shown += [note for note in [self.take_probe()] if note]
                        break
                if self.gather_records(seen):
                    self.searched = (self.searched + [dict(args)])[-8:]
                    shown.append(f'{query}: ' + self.show(seen))
                    if edges and query != noun:
                        edge_seen = (args, seen)
                        continue
                    paged, left = self.edge_pages(tool, edge_seen, seen, edges[0], number, stop_at) if edges and edge_seen else ([], True)
                    shown += paged
                    if not left:
                        break
                    shown += self.more_rows_for_keys(tool, args, seen, stop_at, number)
                    shown += [] if paged else self.sx_early_pages(tool, args, query, number, stop_at)
                    if self.rows_of_item(number) >= self.limits.sx_open_each:
                        break
                else:
                    shown.append(f"{query}: {('the store refused the call: ' + self.show(seen) if _failed(seen) else 'no rows')}")
                    shown += self.edge_pages(tool, edge_seen, seen, edges[0], number, stop_at)[0] if edges and edge_seen and (query == noun) else []
        self.widen_opening(stop_at)
        return self.opening_report(shown)

    def sx_opening_queries(self, item, tool, field):
        wanted = [m.split(':', 1)[1].strip() for m in item.musts if ':' in m and m not in [need for _, need in self.refs]]
        stated = wanted
        wanted = [w for w in wanted if w and len(w.split()) <= 3 and (not re.search(OPEN_NOT, w, re.I)) and (w.lower() not in self.dead_codes)]
        edges = [] if wanted else self.edge_values(stated)
        noun = item.name
        lead = (wanted or edges)[:2]
        tries = list(dict.fromkeys(([' '.join(lead + [noun])] if lead else []) + [noun]))
        if len(noun.split()) > 3:
            tries = list(dict.fromkeys(([self.sx_fit_query(tool, field, lead + [noun], lead) or noun] if lead else []) + [noun]))
        return (edges, noun, tries, wanted)

    def widen_opening(self, stop_at):
        if self.rows and self.roles.get('ask') and (self.msgs_free() > 0):
            start = self.step
            found = [n for n in range(1, len(self.items) + 1) if self.rows_of_item(n)]
            while self.step - start < self.max_steps // self.limits.open_share and self.step < stop_at and (not self.finished):
                if min((self.count_item_records(n) for n in found), default=self.limits.sx_open_each) >= self.limits.sx_open_each:
                    break
                had = len(self.full)
                self.widen()
                if len(self.full) == had:
                    break

    def opening_report(self, shown):
        self.env.gap = self.limits.env_gap
        shown += self.code_rows()
        self.trace.append({'kind': 'first_moves', 'rows': len(self.rows), 'opened': len(self.full)})
        shown += ['read in full: ' + self.page_text(ident, sx_record) for ident, sx_record in self.full.items()]
        proof = self.sx_evidence(list(self.full.values()))
        return '\n'.join(shown + ([proof] if proof else []))

    def edge_values(self, values: list[str]) -> list[str]:

        if 0:

            pass
        out: list[str] = []
        for value in values:
            edge = re.fullmatch(EDGE, value.strip(), re.I) or re.fullmatch(EDGE_AFTER, value.strip(), re.I)
            if edge and edge.group(1).strip().lower() not in self.dead_codes and (edge.group(1).strip() not in out):
                out.append(edge.group(1).strip())
        return out[:1]

    @_soft(lambda: ([], True))
    def edge_pages(self, tool: str, edge: tuple[dict[str, Any], Any] | None, plain: Any, value: str, number: int, stop_at: int) -> tuple[list[str], bool]:
        tokens = set(_value_tokens(value))
        if not edge or not tokens:
            return ([], True)
        args, seen = edge
        states = lambda page: sum((1 for _, sx_record in self.gather_records(page) if tokens <= _text_words(_dump(sx_record))))
        floor, first = (states(plain), states(seen))
        if first <= floor:
            self.trace.append({'kind': 'edge_pages', 'item': number, 'value': value, 'edge': first, 'noun': floor, 'pages': 0})
            return ([], True)
        budget = self.edge_budget(number)
        had = set(self.rows)
        took = 0
        held: list[int] = []
        walked = {_dump(args)}
        while took < budget and (not self.finished) and (self.step < stop_at):
            call = self.next_page(tool, args, seen)
            if call is None:
                break
            mark = _dump(call)
            if mark in walked:
                self.trace.append({'kind': 'edge_loop', 'item': number, 'pages': len(walked)})
                break
            walked.add(mark)
            page = self.cached_page(tool, call)
            if page is None:
                reply = self.see(tool, call)
                if reply is None:
                    break
                page = reply.get('observation')
                took += 1
            args, seen = (call, page)
            held.append(states(seen))
            if held[-1] <= floor:
                break
        fresh = [i for i in self.seen_order if i not in had and self.item_number(i) == number]
        self.trace.append({'kind': 'edge_pages', 'item': number, 'value': value, 'edge': first, 'noun': floor, 'pages': took, 'stating': held, 'rows': len(fresh), 'budget': budget})
        if not took:
            return ([], True)
        return self.sx_edge_line(fresh, took, value, budget)

    def edge_budget(self, number):
        cheapest = self.brief.get('pick') == 'cheapest' or bool(self.need_codes(number))
        budget = 1 + (min(self.limits.sx_early_pages, self.max_steps // self.limits.early_share // max(1, len(self.items))) if cheapest else 0)
        return budget

    def sx_edge_line(self, fresh, took, value, budget):
        title = self.title_key()
        priced = sorted((i for i in fresh if self.buyable(i) and self.price_of(i) is not None), key=lambda i: self.price_of(i) or 0.0)
        low = '; '.join((f"{i} at {self.price_of(i):g} ({str((self.rows.get(i) or {}).get(title) or '')[:60]})" for i in priced[:EARLY_SHOWN]))
        line = f'[Aura] read {took} more pages of the search with the value {value!r} (one step each; its rows state the value more often than the plain search): {len(fresh)} more rows of this item' + (f'; the lowest-priced of them: {low}' if low else '') + '. Their attributes are not read yet.'
        return ([line], took < budget)

    def parts_order(self) -> list[int]:

        if 0:

            pass
        numbers = list(range(1, len(self.items) + 1))
        mains = {main for _, main in self.bound}
        parts = {part for part, _ in self.bound}
        order = sorted(numbers, key=lambda n: 0 if n in parts and n not in mains else 1)
        if order != numbers:
            self.trace.append({'kind': 'parts_first', 'order': order})
        return order

    def sx_part_series(self, main: int) -> list[tuple[str, int]]:
        index = self.fit_index()
        tallies: list[dict[str, int]] = []
        for part in [p for p, m in self.bound if m == main]:
            tally = self.series_tally(part, index)
            if tally:
                tallies.append(tally)
        if not tallies or len(set().union(*tallies)) > LINK_FAMILIES:
            return []
        common = set(tallies[0]).intersection(*tallies[1:])
        return sorted(((c, min((t[c] for t in tallies))) for c in common), key=lambda kv: (-kv[1], kv[0]))

    def series_tally(self, part, index):
        rows = [i for i in self.item_ids(part) if self.buyable(i) and self.phrase_fit(i, part) is not False]
        fam = {i: set((index['marks'].get(i) or {}).get('fam') or []) for i in rows}
        own = any(fam.values())
        tally: dict[str, int] = {}
        for ident in rows:
            for code in fam[ident] if own else {c.upper() for c in self.fit_set(ident, index)}:
                tally[code] = tally.get(code, 0) + 1
        return tally

    @_soft(list)
    def sx_parts_note(self, number: int) -> list[str]:
        if number not in {main for _, main in self.bound} or not self.bound:
            return []
        series = self.sx_part_series(number)[:self.limits.parts_series]
        parts = [p for p, m in self.bound if m == number]
        self.trace.append({'kind': 'parts_series', 'main': number, 'parts': parts, 'series': series})
        if not series:
            return []
        names = ' and '.join((self.items[p - 1].name for p in parts))
        said = ', '.join((f"{code} ({n} row{('s' if n != 1 else '')})" for code, n in series))
        return [f'[Aura] The {names} rows read so far that remain buyable and not ruled out by their own text belong to these series: {said}. Choose the {self.items[number - 1].name} among those that take one of these series (its page names the series or models it takes), so its parts exist.']

    @_part
    def more_rows_for_keys(self, tool: str, args: dict[str, Any], seen: Any, stop_at: int, number: int) -> list[str]:
        call = self.next_page(tool, args, seen)
        if call is None or self.rows_of_item(number) >= self.limits.sx_open_each or self.finished or (self.step >= stop_at):
            return []
        reply = self.see(tool, call)
        if reply is None:
            return []
        return ['next page: ' + self.show(reply.get('observation'))]

    @_soft(list)
    def sx_early_pages(self, tool: str, args: dict[str, Any], query: str, number: int, stop_at: int) -> list[str]:
        if self.brief.get('pick') != 'cheapest' and (not self.need_codes(number)):
            return []
        if self.refs and self.max_steps - self.max_steps // self.limits.early_share < self.limits.follow_plan + self.limits.follow_min:
            return []
        seen = self.read_calls.get(self.call_mark(tool, args))
        if seen is None:
            return []
        room = min(self.limits.sx_early_pages, self.max_steps // self.limits.early_share // max(1, len(self.items)))
        had = set(self.rows)
        read, _ = self.sx_read_on(tool, args, seen, lambda n: n < room and self.step < stop_at)
        fresh = [i for i in self.seen_order if i not in had and self.item_number(i) == number and self.buyable(i) and (self.price_of(i) is not None)]
        self.trace.append({'kind': 'early_pages', 'item': number, 'pages': read, 'rows': len(fresh)})
        if not read or not fresh:
            return []
        return self.sx_early_rows_line(fresh, read, query)

    def sx_early_rows_line(self, fresh, read, query):
        title = self.title_key()
        fresh.sort(key=lambda i: self.price_of(i))
        low = '; '.join((f"{i} at {self.price_of(i):g} ({str((self.rows.get(i) or {}).get(title) or '')[:60]})" for i in fresh[:EARLY_SHOWN]))
        return [f'[Aura] read {read} more pages of "{query}" (one step each): {len(fresh)} more rows of this item; the lowest-priced of them: {low}. Their attributes are not read yet.']

    def code_rows(self) -> list[str]:
        out = []
        for number, item in enumerate(self.items, 1):
            codes = self.need_codes(number)
            if not codes:
                continue
            mine = [i for i in self.seen_order if self.item_number(i) == number]
            rows = sorted((i for i in mine if self.phrase_fit(i, number)), key=self.price_rank)
            sx_others = sum((1 for i in mine if self.phrase_fit(i, number) is False))
            named = ', '.join((self.priced(i) for i in rows[:8])) or 'none yet'
            out.append(f"[Aura] {item.name}: rows whose own text says they fit {', '.join(codes)}: {named}; {sx_others} rows state another fit.")
        return out

    @_part
    def widen(self) -> None:
        tool = self.roles.get('compare')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _kinds(v)), None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])) or self.compare_bare():
            self.widen_singly()
            return
        if self.left() <= self.limits.widen_keep:
            return
        picks = self.sx_compare_picks(props, target)
        if len(picks) < 2:
            self.open_fact_pages(picks, self.limits.widen_keep)
            return
        faults: list[str] = []
        args = _shape({target: picks}, schema, 'args', faults)
        if faults:
            return
        before = len(self.full)
        reply = self.see(tool, args, True)
        if reply is not None:
            rows = self.note_compared(reply, tool, picks)
            self.trace.append({'kind': 'widen', 'ids': picks, 'opened': len(self.full) - before})
            if rows and self.facts_from.get(tool) is False:
                self.widen_singly()
                return
            if len(self.full) == before and len(picks) > 2 and (self.left() > self.limits.widen_keep):
                faults = []
                args = _shape({target: picks[:2]}, schema, 'args', faults)
                if not faults:
                    reply = self.see(tool, args)
                    if reply is not None:
                        self.compare_ok = max(self.compare_ok, len(self.gather_records(reply.get('observation'))))

    def sx_compare_picks(self, props, target):
        cap = min(props[target].get('maxItems') if isinstance(props[target].get('maxItems'), int) else 4, self.compare_room())
        ranked = sorted(self.item_groups(), key=lambda ids: sum((1 for i in ids if i in self.full)))
        lanes = [[i for i in ids if i not in self.full] for ids in ranked]
        picks: list[str] = []
        for round_of in range(cap):
            picks += [lane[round_of] for lane in lanes if round_of < len(lane)]
        picks = picks[:cap]
        return picks

    def note_compared(self, reply, tool, picks):
        seen = reply.get('observation')
        rows = self.gather_records(seen)
        if rows:
            self.facts_from[tool] = self.facts_from.get(tool, False) or any((_sxfact_block(r) for _, r in rows))
            self.compare_ok = max(self.compare_ok, len(rows))
        else:
            self.compare_bad = min(self.compare_bad or 999, len(picks))
        return rows

    def widen_singly(self) -> None:
        tool = self.facts_tool()
        target = self.sx_single_target(tool)
        if not tool or not target:
            return
        wanted = {w for _, need in self.needs_now() for w in re.findall('[a-z0-9]{3,}', re.sub(LIMIT_WORDS, ' ', need.split(':', 1)[-1].lower()))}
        each = self.limits.widen_each if len(self.items) <= 2 else 4
        heads, lanes = self.sx_widen_lanes(wanted, each)
        first = [lane[k] for k in range(self.limits.widen_head) for lane, head in zip(lanes, heads) if k < min(head, len(lane))]
        more = [lane[k] for k in range(each) for lane, head in zip(lanes, heads) if head <= k < len(lane)]
        cap = max(5, 2 * len(lanes) + 2)
        read = self.open_fact_pages(first[:cap][:8], self.limits.widen_first_keep)
        self.open_fact_pages((first[cap:] + more)[:max(0, 10 - len(read))], self.limits.widen_more_keep)

    def sx_widen_lanes(self, wanted, each):
        lanes: list[list[str]] = []
        heads: list[int] = []
        for ids in self.item_groups():
            opened = sum((1 for i in ids if i in self.full))
            pool = [i for i in ids if i not in self.full and self.buyable(i)]
            if self.brief.get('pick') == 'cheapest':
                pool.sort(key=self.price_rank)
            pool.sort(key=lambda i: -len(wanted & set(re.findall('[a-z0-9]{3,}', _dump(self.rows.get(i) or {}).lower()))))
            hits = self.value_hits()
            if hits:
                pool.sort(key=lambda i: -hits.get(i, 0))
            lanes.append(pool[:max(0, each - opened)])
            heads.append(max(0, self.limits.widen_head - opened))
        return (heads, lanes)

    @_part
    def sx_open_rows(self, rows: list[str]) -> bool:
        many, joiner = (self.compare_target(), self.roles.get('compare'))
        tool = self.facts_tool()
        target = self.sx_single_target(tool)
        if many and joiner and (not self.compare_bare()):
            plan = [(joiner, {many: rows[:self.compare_room()]})]
        elif tool and target:
            plan = [(tool, {target: i}) for i in rows[:2]]
        else:
            return False
        cart_steps = len(self.sx_cart_calls({f'#{n}': 1 for n, _ in enumerate(self.items)}, []) or self.items)
        if self.left() < len(plan) + max(self.limits.open_rows_keep, self.tail() + cart_steps):
            return False
        return self.open_by_plan(plan, rows)

    def open_by_plan(self, plan, rows):

        if 0:

            pass
        before = len(self.full)
        for name, args in plan:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(name), 'args', faults)
            if faults:
                return False
            if self.see(name, args, False, True) is None:
                break
        self.trace.append({'kind': 'audit_open', 'rows': rows, 'opened': len(self.full) - before})
        return len(self.full) > before

class SearchQuery:

    def _state(self) -> None:
        self._boot_searchquery = 0
        self.searched: list[dict[str, Any]] = []

    def search_template(self) -> tuple[str, dict[str, Any], str] | None:
        tool = self.roles.get('search')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = _free_texts(props)
        named = [k for k in texts if re.search(QUERY_WORDS, _snake(k), re.I)]
        turns = {self.page_args.get(tool or ''), (self.shapes.get(tool or '') or {}).get('next_arg')}
        alone = lambda a: not any((k not in named and k not in turns and (not isinstance((props.get(k) or {}).get('enum'), list)) and (v not in (None, '')) for k, v in a.items()))
        told = self.brief.get('search_words') if isinstance(self.brief.get('search_words'), dict) else {}
        proven = [a for a in self.searched if alone(a)] if named else list(self.searched)
        if named and (not proven) and (told.get('field') in props):
            return None
        for args in reversed(proven or self.searched):
            fields = [k for k in named or texts if isinstance(args.get(k), str) and re.search('[a-z]', args[k], re.I)]
            if not named:
                fields = self.sx_fields_by_use(fields)
            if fields and tool:
                field = fields[0]
                keep = self.sx_kept_args(args, field, props, schema)
                self.sx_usual_modes(proven, field, keep, props)
                return (tool, keep, field)
        return None

    def sx_fields_by_use(self, fields):
        sx_labels = {str(r.get(self.sx_category_key()) or '').strip().lower() for r in self.rows.values()} - {''} if self.sx_category_key() else set()
        fields = [k for k in fields if len({str(a.get(k)) for a in self.searched if a.get(k)}) >= 2 and any((len(str(a.get(k)).split()) >= 2 for a in self.searched)) and (not any((str(a.get(k) or '').strip().lower() in sx_labels for a in self.searched)))]
        return fields

    def sx_kept_args(self, args, field, props, schema):
        keep = {k: v for k, v in args.items() if k != field and (isinstance((props.get(k) or {}).get('enum'), list) or k in (schema.get('required') or []))}
        cat_key = self.sx_category_key()
        shelves = {_words(item.shelf or '') for item in self.items} | {_words(item.name) for item in self.items}
        shelves |= {_words(str(row.get(cat_key) or '')) for row in self.rows.values()} if cat_key else set()
        keep = {k: v for k, v in keep.items() if k in (schema.get('required') or []) or not isinstance(v, str) or (_words(v) not in shelves and (not any(({w for w in _stem(v) if len(w) >= 4} & {w for w in _stem(s) if len(w) >= 4} for s in shelves if s))))}
        return keep

    def sx_usual_modes(self, proven, field, keep, props):
        worded = [a for a in proven or self.searched if isinstance(a.get(field), str) and re.search('[a-z]', a[field], re.I)]
        for k in list(keep):
            if isinstance((props.get(k) or {}).get('enum'), list):
                used = [_dump(a[k]) for a in worded if k in a]
                if used:
                    best = max(used, key=used.count)
                    keep[k] = next((a[k] for a in worded if k in a and _dump(a[k]) == best))

    def sx_value_words(self, number: int) -> list[tuple[str, bool]]:
        out = []
        told = self.items[number - 1].told
        for n, need in self.needs_now():
            if n != number or ':' not in need:
                continue
            if need in [m for _, m in self.refs]:
                self.add_read_value(need, out, told)
                continue
            value = need.split(':', 1)[1].strip()
            edge = re.search(FLOOR, value, re.I)
            if edge:
                if need in told:
                    out.append((edge.group(1).strip(), True))
                continue
            if not value or re.search('\\b(?:not|no|other than|unlike|alongside|listing|page|shown|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I):
                continue
            if value.lower() not in self.dead_codes:
                out.append((value, need in told))
        return _sxdistinct_values(out)

    def add_read_value(self, need, out, told):

        if 0:

            pass
        read = self.ref_values.get(need)
        if read and (not self.negated_ref(need)) and (read.lower() not in self.dead_codes) and (len(read.split()) <= 3):
            out.append((read, need in told))

    def value_forms(self, number: int) -> dict[str, list[str]]:
        floors = self.floor_values(number)
        return {value: _value_forms(value, value in floors) + self.glued_forms(value) for value, _ in self.sx_value_words(number)}

    def glued_forms(self, value: str) -> list[str]:
        if not re.fullmatch('\\d ?[a-z]{2,}', ' '.join(value.lower().split())):
            return []
        texts = [_dump(sx_record) for sx_record in self.full.values()] + [_dump(row) for ident, row in self.rows.items() if ident not in self.full]
        return _sxglued_forms(value, texts)

    def sx_trail_glued(self, before: dict[str, str]) -> dict[int, dict[str, str]]:
        out: dict[int, dict[str, str]] = {}
        for number, need in self.refs:
            read = self.ref_values.get(need)
            if not read or before.get(need) == read or self.negated_ref(need) or (number not in self.unheld_items()):
                continue
            forms = self.glued_forms(read)
            if forms:
                out.setdefault(number, {})[read] = forms[0]
                self.trace.append({'kind': 'glued_value', 'item': number, 'value': read, 'form': forms[0]})
        return out

    def floor_values(self, number: int) -> set[str]:

        if 0:

            pass
        return {edge.group(1).strip() for n, need in self.needs_now() if n == number and ':' in need for edge in [re.search(FLOOR, need.split(':', 1)[1].strip(), re.I)] if edge}

    def value_template(self) -> tuple[str, dict[str, Any], str] | None:
        plan = self.search_template()
        tool = self.roles.get('search')
        if plan or not tool:
            return plan
        schema = self.schemas.get(tool) or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        fixed, named_tool, said, spec = self.sx_told_search(tool)
        if said in spec and 'string' in _kinds(spec[said]) and ('enum' not in spec[said]):
            faults: list[str] = []
            base = _shape({**fixed, said: 'x'}, self.schemas.get(named_tool), 'args', faults)
            if not faults:
                base.pop(said, None)
                return (named_tool, base, said)
        return self.sx_template_by_schema(props, required, tool)

    def sx_told_search(self, tool):
        told = self.brief.get('search_words') if isinstance(self.brief.get('search_words'), dict) else {}
        said, fixed = (told.get('field') if isinstance(told.get('field'), str) else None, told.get('args') if isinstance(told.get('args'), dict) else {})
        named_tool = told.get('tool') if isinstance(told.get('tool'), str) and told.get('tool') in self.schemas else tool
        spec = (self.schemas.get(named_tool) or {}).get('properties') or {}
        return (fixed, named_tool, said, spec)

    def sx_template_by_schema(self, props, required, tool):
        named = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and ('enum' not in v) and re.search(QUERY_WORDS, _snake(k), re.I)]
        last = self.searched[-1] if self.searched else {}
        enums = {k: v['enum'] for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and (len(v['enum']) >= 2)}
        modes = []
        for key, options in enums.items():
            reads = [o for o in options if isinstance(o, str) and re.search(QUERY_WORDS, o, re.I)]
            sx_others = [o for o in options if o != last.get(key)]
            if len(reads) == 1:
                modes.append((key, reads[0]))
            elif key in required and len(options) == 2 and (len(sx_others) == 1):
                modes.append((key, sx_others[0]))
        if len(named) != 1 or len(modes) > 1 or (enums and (not modes)):
            return None
        base = {k: last[k] for k in required if k in last and k != named[0]}
        base.update(modes)
        return (tool, base, named[0])

    @_part
    def value_search(self, numbers: list[int], swap: dict[int, dict[str, str]] | None=None) -> str:
        plan = self.value_template()
        if not plan or self.left() < self.tail() + self.limits.value_room:
            return ''
        tool, base, field = plan
        seen: list[str] = []
        budget = min(8, self.left() - self.tail() - self.limits.value_keep)
        for number in numbers:
            pairs = self.sx_value_words(number)
            forms = (swap or {}).get(number) or {}
            pairs = [(forms.get(v, v), told or v in forms) for v, told in pairs] if forms else pairs
            item = self.items[number - 1]
            values = [v for v, _ in pairs]
            fresh = [v for v, told in pairs if told]
            if not fresh or budget <= 2:
                continue
            if self.store_mode == 'single':
                budget -= self.single_values(number, tool, base, field, fresh, budget, seen)
                continue
            tries, values = self.sx_word_tries(fresh, values, item)
            for words in tries[:2]:
                if not words:
                    continue
                faults: list[str] = []
                args = _shape({**base, field: ' '.join(words)}, self.schemas.get(tool), 'args', faults)
                if faults or self.finished:
                    break
                observation = self.cached_page(tool, args)
                if observation is None:
                    reply = self.see(tool, args)
                    budget -= 1
                    if reply is None:
                        break
                    observation = reply.get('observation')
                cat_key = self.sx_category_key()
                found = [i for i, _ in self.gather_records(observation)]
                cheapest = self.brief.get('pick') == 'cheapest'
                budget, found, whole = self.sx_pages_ahead(cheapest, tool, observation, budget, args, found)
                rows = self.sx_rows_to_open(found, cat_key, item, cheapest, number)
                seen.append(f'{_dump(args.get(field))}: ' + (', '.join(rows[:6]) or 'no row of that kind') + whole)
                if rows:
                    opened = self.open_fact_pages([i for i in rows if i not in self.full][:min(3, budget)], self.tail() + self.limits.value_keep)
                    budget -= len(opened)
                    if opened:
                        seen.append('opened: ' + ' | '.join(opened)[:2400])
                    break
        if not seen:
            return ''
        self.trace.append({'kind': 'value_search', 'seen': [s[:200] for s in seen]})
        if self.store_mode == 'single':
            return "[Aura searched each such item's requirement values one word at a time, read the result with the fewest matches to its end and opened the rows more of the words found] " + '\n'.join(seen)
        return "[Aura searched each such item's requirement values together and read the first fitting-kind rows] " + '\n'.join(seen)

    def sx_word_tries(self, fresh, values, item):
        lead = [v for v in fresh if len(v.split()) == 1 or re.fullmatch(AMOUNT, v, re.I)]
        values = lead + [v for v in values if v not in lead]
        stated = [i for i, v in enumerate(values) if v not in fresh]
        drop = stated[-1] if stated else 0
        tries = [values, values[:drop] + values[drop + 1:]] if len(values) > 1 else [[values[0], item.name], values] if lead else [values]
        return (tries, values)

    def sx_pages_ahead(self, cheapest, tool, observation, budget, args, found):
        page = self.paging(tool, observation) if cheapest and tool in self.shapes else None
        ahead = -(-(page[0] - page[1]) // page[1]) if page and page[3] is not None and (page[0] > page[1]) else 0
        whole = ''
        if 0 < ahead < budget:
            took, _ = self.sx_read_on(tool, args, observation, lambda n: n < ahead)
            budget -= took
            cover = next((c for c in self.sx_coverage() if c.mark == self.call_mark(tool, args)), None)
            found = list(cover.ids) if cover else found
            whole = f' (read {len(found)} of its {page[0]} rows, the cheapest first)'
            self.trace.append({'kind': 'value_pages', 'pages': took, 'rows': len(found), 'of': page[0]})
        return (budget, found, whole)

    def sx_rows_to_open(self, found, cat_key, item, cheapest, number):
        cap = self.budget if isinstance(self.budget, (int, float)) else None
        prices = [self.price_of(i) for i in found]
        if cap is not None and prices and all((p is not None and p > 10 * cap for p in prices)):
            cap = None
        rows = [i for i in found if self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))) and (cap is None or (self.price_of(i) or 0) <= cap)]
        if cheapest:
            rows.sort(key=self.price_rank)
        home = self.home_label(number)
        if cat_key and home:
            rows.sort(key=lambda i: _words(str((self.rows.get(i) or {}).get(cat_key) or '')) != home)
        rows = self.open_order(rows, number)
        return rows

    def several_words(self, name: str, args: Any) -> bool:

        if 0:

            pass
        if self.store_mode != 'single' or not isinstance(args, dict):
            return False
        plan = self.value_template()
        if not plan or name != plan[0]:
            return False
        text = args.get(plan[2])
        return isinstance(text, str) and len(text.split()) > 1

class Search(SearchStore, SearchDepth, SearchCaps, SearchRank, SearchHunt, SearchOpening, SearchQuery):

    def _state(self) -> None:
        self._boot_search = 0
        SearchStore._state(self)
        SearchDepth._state(self)
        SearchCaps._state(self)
        SearchRank._state(self)
        SearchHunt._state(self)
        SearchOpening._state(self)
        SearchQuery._state(self)

class Interview:

    def _state(self) -> None:
        self._boot_interview = 0
        self.asked = False
        self.lane_misses: dict[int, int] = {}
        self.plan_order: list[int] = []
        self.lanes: dict[int, list[str]] = {}
        self.lane_found: dict[int, int] = {}
        self.lane_spent: dict[int, int] = {}
        self.lane_used: dict[int, set[str]] = {}
        self.late_asked = False
        self.one_product: set[int] = set()
        self.list_asks = 0
        self.follow_up: list[tuple[int, list[str], bool]] = []
        self.ask_mode = 'lists'
        self.wide_ok = False
        self.mode_set: set[str] = set()
        self.hear_reads = 0
        self.quiet_lists: list[tuple[int, list[str]]] = []

    def may_interview(self) -> bool:
        if self.asked or not self.roles.get('ask') or self.msgs_free() <= 0:
            return False
        if self.left() <= self.limits.ask_keep or self.clock() > self.limits.ask_by:
            return False
        opened = len(self.full)
        if self.loop_calls < self.limits.ask_turns and (not all((self.count_item_records(n) for n in range(1, len(self.items) + 1)))):
            return False
        if opened >= 3 * len(self.items) + 1:
            return True
        return self.step >= max(self.limits.ask_after, self.max_steps // self.limits.ask_share)

    def sx_message_args(self, text: str) -> dict[str, Any] | None:
        name = self.roles.get('ask')
        schema = self.schemas.get(name or '') or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and ('enum' not in v) and ('const' not in v)]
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
        return self.fill_required(args, required, props, schema)

    def fill_required(self, args, required, props, schema):
        if not args:
            return None
        for key in required:
            if key not in args:
                args[key] = _sxfiller(props.get(key) or {})
                if args[key] is None:
                    return None
        faults: list[str] = []
        args = _shape(args, schema, 'args', faults)
        return None if faults else args

    @_part
    def sx_interview(self) -> str:
        self.asked = True
        if self.msgs_free() <= 0:
            return ''
        self.widen()
        self.probe_first('plan')
        count = self.msg_limit - self.msg_used
        self.set_lanes(self.plan_lanes(max(count, self.list_cap()) if self.listing else count))
        self.follow_up = []
        sent: list[tuple[int, str, str]] = []
        told: list[str] = []
        while self.msgs_free() > 0 and (not self.finished) and (self.left() > self.limits.question_keep) and (self.clock() < self.limits.question_by):
            self.probe_first('send')
            batch = self.sx_ask_next(told)
            if not batch:
                break
            sent += batch
        chain, searched = self.search_found()
        return self.sx_interview_summary(told, sent, chain, searched)

    def search_found(self):
        found_items = [n for n in self.lane_found if self.lane_found[n] > 0]
        before = dict(self.ref_values)
        chain = self.pre_chain_walk()
        glued = self.sx_trail_glued(before)
        found_items += [n for n in sorted(glued) if n not in found_items]
        searched = self.value_search(found_items, glued) if found_items else ''
        return (chain, searched)

    def sx_interview_summary(self, told, sent, chain, searched):
        if told:
            self.version += 1
        lines = [f'Q: {q}\nA: {a}' for _, q, a in sent]
        summary = "Aura's interviewer asked the shopper (each question used one step):\n" + '\n'.join(lines)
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

    def sx_late_question(self) -> str:
        if self.late_asked or not self.roles.get('ask') or self.msg_used >= self.msg_limit:
            return ''
        if any((p['when'] == 'order' and p['messages'] > 0 for p in self.process)):
            if not self.held:
                return ''
            if self.notes:
                if not self.spare_kept:
                    self.spare_kept = True
                    self.trace.append({'kind': 'spare_kept', 'notes': len(self.notes)})
                return ''
            if self.msg_limit - self.msg_used <= self.reserve:
                return ''
            if self.approval_due() and (self.held_kept or (any(self.lane_used.values()) and bool(self.lane_used.get(self.late_item())))):
                if not self.held_kept:
                    self.held_kept = True
                    self.trace.append({'kind': 'held_kept', 'item': self.late_item(), 'left': self.left()})
                return ''
        held = bool(self.held) and self.approval_due()
        steps, by = (self.limits.held_steps, self.limits.last_turn) if held else (self.limits.late_steps, self.limits.late_by)
        if self.left() < steps or self.clock() > by or (not self.judges()):
            if held:
                self.trace.append({'kind': 'held_unspent', 'left': self.left(), 'clock': round(self.clock(), 1)})
            return ''
        return self.sx_ask_late()

    def sx_ask_late(self):
        self.late_asked = True
        self.held = 0
        if not self.lanes:
            self.probe_first('plan')
            self.set_lanes(self.plan_lanes(self.list_cap() if self.listing else 1))
        told: list[str] = []
        budget = self.budget
        self.probe_first('send')
        had = [len(item.told) for item in self.items]
        batch = self.sx_ask_next(told, self.limits.late_steps - 2)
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
        summary = f'Aura asked the shopper one more question before checking out (one step):\nQ: {question}\nA: {answer}\nNew firm requirements from this answer: ' + '; '.join(told) + '. The cart was not checked out: check each line against them (search again with the new values where needed), fix the cart, then check out.'
        pointed = [need for _, need in self.refs if any((need in t for t in told))]
        if pointed:
            summary += ' These take their value from another listing: ' + ' | '.join(pointed) + '. Find that listing, open its page in full, and open every listing its page refers to; the last page gives the value.'
        searched = self.late_value_search(had, number)
        return summary + ('\n' + searched if searched else '')

    @_soft('')
    def late_value_search(self, had: list[int], asked: int=0) -> str:
        numbers = self.sx_unstated_items(had, asked)
        self.trace.append({'kind': 'late_value_search', 'items': numbers, 'asked': asked, 'held': [n for n in range(1, len(self.items) + 1) if n not in self.unheld_items()]})
        return self.value_search(numbers) if numbers else ''

    def sx_unstated_items(self, had, asked):
        cart = self.cart_ids()
        numbers: list[int] = []
        for number, (item, size) in enumerate(zip(self.items, had), 1):
            new = [m.split(':', 1)[1].strip() for m in item.told[size:] if ':' in m and m not in item.dropped]
            tokens = [set(_value_tokens(v)) for v in new if _value_tokens(v)]
            if not new and number != asked:
                continue
            lines = [i for i in cart if self.item_number(i) == number]
            stated = bool(lines) and bool(tokens) and any((all((t <= _text_words(_dump(self.full.get(i) or self.rows.get(i) or {})) for t in tokens)) for i in lines))
            if not stated:
                numbers.append(number)
        return numbers

    def late_item(self) -> int:
        follow = [f for f in self.follow_up if not self.told_about(f[0], f[1][0])]
        if follow:
            return follow[0][0]
        return self.sx_next_ask(self.lanes, self.lane_found, self.lane_spent, self.lane_used)[0] if self.lanes else 0

    def home_label(self, number: int) -> str:
        cat_key = self.sx_category_key()
        if not cat_key:
            return ''
        item = self.items[number - 1]
        for pool in (self.full, self.rows):
            counts: dict[str, int] = {}
            for sx_record in pool.values():
                label = str(sx_record.get(cat_key) or '')
                if label and self.owns(item, label):
                    counts[_words(label)] = counts.get(_words(label), 0) + 1
            for name in (item.shelf, item.name):
                if _words(name) in counts:
                    return _words(name)
            if counts:
                return max(counts, key=lambda label: counts[label])
        return ''

    def sx_groups_for(self, free: int) -> list[list[int]]:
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
            number, sx_labels = parts[0]
            fitted, text = self.fit_ask(number, sx_labels, False)
            if not fitted:
                return []
            batch = self.send([(number, sx_labels[0], text)], floor)
            if batch:
                self.finish_ask(number, fitted, False, batch, told)
            return batch
        text = ''
        while True:
            for size in range(share, 0, -1):
                pieces = [f"{', '.join(sx_labels[:size][:-1])} or {sx_labels[:size][-1]}" if len(sx_labels[:size]) >= 2 else sx_labels[0] for _, sx_labels in parts]
                text = ', and '.join((f'what {piece} for the {self.item_said(number)}' for piece, (number, _) in zip(pieces, parts)))
                text = 'W' + text[1:].replace(' for the ', ' would you like for the ', 1) + '?'
                args = self.sx_message_args(text)
                if args and _says(args, text):
                    parts = [(number, sx_labels[:size]) for number, sx_labels in parts]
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
        self.count_ask()
        had = [len(item.told) for item in self.items]
        size = sum((len(sx_labels) for _, sx_labels in parts))
        heard = self.sx_hear([(0, text, batch[0][2])], (LIGHT, HEAVY), [size])
        heard.pop('free', None)
        self.sx_take_heard(heard, told)
        answered = False
        for number, sx_labels in parts:
            new = self.items[number - 1].told[had[number - 1]:]
            if new:
                answered = True
                self.lane_found[number] = self.lane_found.get(number, 0) + 1
                self.finalize_prefs(number, sx_labels, False, list(new), False)
        crowded = any((_count(x) == 1 for x in _items(heard.get('crowded'))))
        if crowded and (not answered):
            self.lists_off(first)
            return batch
        for number, sx_labels in parts:
            if not self.items[number - 1].told[had[number - 1]:]:
                self.quiet_lists.append((number, list(sx_labels)))
        if not answered:
            self.lane_used.setdefault(first, set()).add(_words(parts[0][1][0]))
        self.trace.append({'kind': 'mixed_ask', 'parts': parts, 'answered': answered})
        return batch

    def finish_ask(self, number: int, sx_labels: list[str], shown: bool, batch: list[tuple[int, str, str]], told: list[str]) -> None:
        self.lane_spent[number] = self.lane_spent.get(number, 0) + 1
        self.count_ask()
        had = [len(item.told) for item in self.items]
        heard = self.sx_hear(batch, (LIGHT, HEAVY), [len(sx_labels)] * len(batch))
        self.list_free = [str(e['property']) for e in _items(heard.get('free')) if isinstance(e, dict) and e.get('property')]
        if len(sx_labels) > 1:
            heard.pop('free', None)
        self.sx_take_heard(heard, told)
        new = [need for item, size in zip(self.items, had) for need in item.told[size:]]
        for n, (item, size) in enumerate(zip(self.items, had), 1):
            if len(item.told) > size:
                self.lane_found[n] = self.lane_found.get(n, 0) + 1
        crowded = any((_count(x) == 1 for x in _items(heard.get('crowded'))))
        answered = {self.sx_answered_label(sx_labels, [need]) for need in new} - {-1}
        if len(sx_labels) > 1 and (not crowded) and (len(answered) >= 2) and self.listing and (not self.wide_ok):
            self.wide_ok = True
            self.trace.append({'kind': 'wide_on', 'item': number, 'new': len(new), 'msgs': self.msg_limit})
        self.finalize_prefs(number, sx_labels, shown, new, crowded)

    def list_cap(self) -> int:

        if 0:

            pass
        return LIST_SIZE if len(self.items) == 1 else LIST_MIXED

    def list_now(self) -> int:

        if 0:

            pass
        wide = self.wide_ok
        if self.msgs_free() <= 1:
            return max(self.limits.list_last, self.limits.list_wide if wide else 0)
        return self.limits.list_wide if wide else self.limits.list_pair

    @property
    def listing(self) -> bool:
        if 0:
            pass
        return self.ask_mode != 'single'

    def lists_off(self, number: int) -> None:
        self.wide_ok = False
        if self.listing:
            self.ask_mode = 'single'
            self.trace.append({'kind': 'lists_off', 'item': number})
        self.sx_clear_quiet()

    def sx_clear_quiet(self) -> None:
        if not self.quiet_lists:
            return
        cleared = 0
        for number, sx_labels in self.quiet_lists:
            used = self.lane_used.setdefault(number, set())
            for label in sx_labels:
                if _words(label) not in used:
                    used.add(_words(label))
                    cleared += 1
        self.follow_up = [f for f in self.follow_up if _words(f[1][0]) not in self.lane_used.get(f[0], set())]
        self.trace.append({'kind': 'quiet_cleared', 'lists': len(self.quiet_lists), 'labels': cleared})
        self.quiet_lists = []

    def count_ask(self) -> None:

        if 0:

            pass
        if self.ask_mode == 'probe':
            self.ask_mode = 'lists'
        self.list_asks += 1

    def probe_first(self, stage: str) -> None:

        if 0:

            pass
        if stage in self.mode_set or not self.listing or (not self.roles.get('ask')) or (self.msg_used > 0):
            return
        self.mode_set.add(stage)
        self.ask_mode = 'probe'

    def set_lanes(self, lanes: dict[int, list[str]]) -> None:

        if 0:

            pass
        self.lanes = lanes
        self.lane_found = {n: 0 for n in self.lanes}
        self.lane_spent = {n: 0 for n in self.lanes}
        self.lane_used = {n: set() for n in self.lanes}

    def sx_next_ask(self, lanes: dict[int, list[str]], found: dict[int, int], spent: dict[int, int], used: dict[int, set[str]]) -> tuple[int, list[str]]:
        first = {n: i for i, n in enumerate(self.plan_order)}
        for number in sorted(lanes, key=lambda n: (found.get(n, 0) > 0, spent.get(n, 0), first.get(n, len(first) + n))):
            left = [label for label in lanes[number] if _words(label) not in used[number] and (not self.told_about(number, label))]
            if left:
                return (number, left[:self.list_now() if self.listing else 1])
        return (0, [])

    def told_about(self, number: int, label: str) -> bool:

        if 0:

            pass
        mine = _spelled(label)
        return any((_names(mine, _spelled(t.split(':', 1)[0])) for t in self.items[number - 1].told))

    def ask_text(self, number: int, sx_labels: list[str], shown: bool=False) -> str:
        if len(sx_labels) >= 2:
            return f"What {', '.join(sx_labels[:-1])} or {sx_labels[-1]} would you like for the {self.item_said(number)}?"
        return self.question(number, sx_labels[0], self.samples(number, sx_labels[0]) if shown else None)

    def fit_ask(self, number: int, sx_labels: list[str], shown: bool) -> tuple[list[str], str]:
        for size in range(len(sx_labels), 0, -1):
            text = self.ask_text(number, sx_labels[:size], shown)
            args = self.sx_message_args(text)
            if args and _says(args, text):
                return (sx_labels[:size], text)
        return ([], '')

    def sx_ask_next(self, told: list[str], floor: int=6) -> list[tuple[int, str, str]]:
        for _ in range(LIST_SIZE):
            self.follow_up = [f for f in self.follow_up if not self.told_about(f[0], f[1][0])]
            if self.follow_up:
                number, sx_labels, shown = self.follow_up.pop(0)
            else:
                number, sx_labels = self.sx_next_ask(self.lanes, self.lane_found, self.lane_spent, self.lane_used)
                shown = False
            if not sx_labels:
                return []
            fitted, text = self.fit_ask(number, sx_labels, shown)
            if not fitted and shown:
                fitted, text = self.fit_ask(number, sx_labels, False)
            if fitted:
                break
            self.lane_used.setdefault(number, set()).add(_words(sx_labels[0]))
            self.trace.append({'kind': 'ask_too_long', 'item': number, 'label': sx_labels[0]})
        else:
            return []
        sx_labels = fitted
        batch = self.send([(number, sx_labels[0], text)], floor)
        if not batch:
            return []
        self.finish_ask(number, sx_labels, shown, batch, told)
        return batch

    def finalize_prefs(self, number: int, sx_labels: list[str], shown: bool, new: list[str], crowded: bool) -> None:
        used = self.lane_used.setdefault(number, set())
        if len(sx_labels) == 1:
            used.add(_words(sx_labels[0]))
            if crowded:
                self.lists_off(number)
            if new or not crowded:
                return
            if number not in self.one_product and self.name_parts(number):
                self.one_product.add(number)
                self.trace.append({'kind': 'one_product', 'item': number, 'said': self.item_said(number)})
                self.follow_up.insert(0, (number, sx_labels, shown))
            return
        if crowded and (not new):
            self.lists_off(number)
            used = self.lane_used.get(number, set())
            first = next((label for label in sx_labels if _words(label) not in used), None)
            if first is not None:
                self.follow_up.insert(0, (number, [first], False))
            return
        if not crowded and len(sx_labels) <= self.limits.list_short:
            used.update((_words(label) for label in sx_labels))
            self.trace.append({'kind': 'list_closed', 'item': number, 'done': list(sx_labels), 'next': [], 'short': True})
            return
        if not crowded and self.wide_ok and new:
            free = [label for label in sx_labels if any((_same_property(label, prop.split(':')[0]) for prop in self.__dict__.get('list_free') or []))]
            if free:
                used.update((_words(label) for label in free))
                self.trace.append({'kind': 'list_free', 'item': number, 'free': free})
        self.reorder_lane(new, sx_labels, number, used)

    def reorder_lane(self, new, sx_labels, number, used):
        hit = self.sx_answered_label(sx_labels, new) if new else -1
        if self.listing:
            self.quiet_lists.append((number, [label for i, label in enumerate(sx_labels) if i != hit]))
        ahead = sx_labels[hit + 1:] if hit >= 0 else sx_labels[:0:-1]
        used.update((_words(label) for label in sx_labels[:max(hit, 0) + 1]))
        rest = [label for label in self.lanes.get(number) or [] if label not in sx_labels]
        self.lane_misses[number] = 0 if hit >= 0 else self.lane_misses.get(number, 0) + 1
        if self.lane_misses[number] and self.lane_misses[number] % 2 == 0:
            ahead = [label for _, _, label in sorted(((abs(i - (len(ahead) - 1) / 2), i, label) for i, label in enumerate(ahead)))]
            self.lanes[number] = rest + ahead
        else:
            self.lanes[number] = ahead + rest
        self.trace.append({'kind': 'list_closed', 'item': number, 'done': sx_labels[:hit + 1], 'next': ahead[:4]})

    def sx_answered_label(self, sx_labels: list[str], new: list[str]) -> int:
        seen: dict[str, set[str]] = {}
        for _, key, _, values in self.sx_key_table():
            seen.setdefault(_words(key), set()).update((w for v in values for w in _roots(v)))
        hits = []
        for need in new:
            prop, _, value = need.partition(':')
            scores = [len(_spelled(label) & _spelled(prop)) for label in sx_labels]
            if max(scores, default=0) == 0:
                scores = [len(seen.get(_words(label), set()) & _roots(value)) for label in sx_labels]
            if max(scores, default=0) > 0:
                hits.append(scores.index(max(scores)))
        return min(hits) if hits else -1

    def sx_lane_keys(self, number: int, table: list[tuple[str, str, int, list[str]]]) -> list[str]:
        item = self.items[number - 1]
        settled = [_stem(m.split(':', 1)[0]) for m in item.musts]
        rows = self.sx_rows_by_weight(table, number)
        every = [key for _, key, _, _ in rows if not any((_names(prop, _stem(key)) for prop in settled))]
        keys = [key for key in every if not re.search(NOT_PROPERTY, key) or re.search('\\w[ _]models?\\b', key)]
        return [key for key in keys if not re.search(CATCH_ALL, key)] + [key for key in keys if re.search(CATCH_ALL, key)] + [key for key in every if key not in keys]

    def sx_rows_by_weight(self, table, number):
        rows = [(label, key, carried, len(values)) for label, key, carried, values in table if self.owner_of(label) == number]
        measured = {key: sum((1 for v in values if re.match('^\\s*[\\d.,/x -]+\\s*[a-z]{0,6}\\s*$', v))) * 2 > len(values) for _, key, _, values in table}
        if len(self.items) == 1 and (not rows):
            rows = [(label, key, carried, len(values)) for label, key, carried, values in table]
        rows.sort(key=lambda r: (r[3] <= 1 and r[2] >= SAME_VALUE_MIN, -r[2], measured.get(r[1], False), -r[3]))
        return rows

    def adopt_labels(self) -> None:
        cat_key = self.sx_category_key()
        if len(self.items) < 2 or not cat_key:
            return
        self.split_part_shelves()
        sx_labels = {str(sx_record.get(cat_key) or '') for sx_record in self.full.values()} - {''}
        strays = [label for label in sx_labels if not self.owner_of(label)]
        orphans = [n for n in range(1, len(self.items) + 1) if not any((self.owner_of(label) == n and label not in self.adopted for label in sx_labels))]
        if strays and len(orphans) == 1:
            self.adopted.update({label: orphans[0] for label in strays})
            self.trace.append({'kind': 'adopted', 'item': orphans[0], 'labels': strays})

    @_part
    def plan_lanes(self, count: int) -> dict[int, list[str]]:
        self.adopt_labels()
        table = self.sx_key_table()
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
        plan = self.draft_interview_plan(count, settled, listing)
        lanes: dict[int, list[str]] = {n: [] for n in range(1, len(self.items) + 1)}
        hinted: dict[int, set[str]] = {n: set() for n in lanes}
        for pick in _items(plan.get('ask')):
            if not isinstance(pick, dict):
                continue
            number = min(max(1, _count(pick.get('item') or 1) or 1), len(self.items))
            label = re.split('\\s+(?:and|or)\\s+|[/,;(]', str(pick.get('label') or ''))[0].strip().rstrip('?.')
            if not label or len(label.split()) > 5:
                continue
            if all((_words(label) != _words(other) for other in lanes[number])):
                lanes[number].append(label)
            if str(pick.get('hint') or '').strip():
                hinted[number].add(_words(label))
                if number not in self.plan_order:
                    self.plan_order.append(number)
        return self.lanes_in_order(lanes, table, hinted, plan)

    def draft_interview_plan(self, count, settled, listing):
        prompt = PLAN.replace('COUNT', str(max(1, count))) + '\n\nREQUEST:\n' + self.request + '\n\nITEMS:\n' + '\n'.join(settled)
        first = [str(x) for x in _items(self.brief.get('ask_first')) if str(x).strip()]
        if first:
            prompt += '\n\nASK FIRST (the request asks to be asked about these):\n' + '\n'.join(first)
        prompt += '\n\nATTRIBUTE KEYS SEEN:\n' + ('\n'.join(listing) or '(no full listing records yet)')
        plan = self.ask('plan', prompt) or {}
        return plan

    def lanes_in_order(self, lanes, table, hinted, plan):
        for number in lanes:
            keys = self.sx_lane_keys(number, table)
            read = max(1, self.count_item_records(number))
            own: dict[str, float] = {}
            named = _spelled(self.items[number - 1].name) | _spelled(self.items[number - 1].shelf)
            for label, key, carried, _ in table:
                if self.owner_of(label) == number:
                    own[key] = max(own.get(key, 0.0), carried / read)
                    named |= _spelled(label)

            def sx_spelled(label: str) -> str:
                plain = lambda text: re.sub('our\\b', 'or', re.sub('(?<=[a-z]{3})s\\b', '', _words(text)))
                same = next((k for k in own if plain(k) == plain(label)), None)
                if same is not None:
                    return same
                mine = _spelled(label)
                wider = [k for k in own if mine and mine < _spelled(k) and (_spelled(k) - mine <= named)]
                return wider[0] if len(wider) == 1 else label

            def share_of(label: str) -> float:

                if 0:

                    pass
                if _words(label) in own:
                    return own[_words(label)]
                near = [s for k, s in own.items() if _names(_stem(label), _stem(k)) or _names(_stem(k), _stem(label))]
                return max(near) if near else 0.0
            hinted[number] = {_words(sx_spelled(h)) for h in hinted[number]}
            lane = []
            for pick in lanes[number]:
                if all((_words(sx_spelled(pick)) != _words(other) for other in lane)):
                    lane.append(sx_spelled(pick))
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
        self.trace.append({'kind': 'plan', 'ask': _clip(plan.get('ask'), 120), 'lanes': {n: v[:8] for n, v in lanes.items()}})
        return lanes

    def name_parts(self, number: int) -> list[str]:

        if 0:

            pass
        name = self.items[number - 1].name
        if not re.search('\\band\\b', name, re.I):
            return []
        parts = [p.strip() for p in re.split('\\s*(?:,|\\band\\b)\\s*', name, flags=re.I) if p.strip()]
        return parts if len(parts) >= 2 and all((re.search('[a-z]{3}(?<![su])s$', p, re.I) for p in parts)) else []

    def item_said(self, number: int) -> str:

        if 0:

            pass
        item = self.items[number - 1]
        parts = self.name_parts(number)
        if not parts:
            return item.name
        if number not in self.one_product:
            return re.sub('\\band\\b', 'or', item.name, flags=re.I)
        return self.named_part(item, parts)

    def named_part(self, item, parts):
        cat_key = self.sx_category_key()
        rows = [row for row in self.rows.values() if not cat_key or self.owns(item, str(row.get(cat_key) or ''))]
        named = [_roots(' '.join((str(v) for k, v in row.items() if k != cat_key and isinstance(v, str)))) for row in rows]
        hits = {p: sum((1 for words in named if _roots(p.split()[-1]) & words)) for p in parts}
        return max(parts, key=lambda p: (hits[p], -parts.index(p)))

    def question(self, number: int, label: str, samples: list[str] | None=None) -> str:

        if 0:

            pass
        text = f'What {label} would you like for the {self.item_said(number)}'
        return text + (f', for example {samples[0]} or {samples[1]}?' if samples else '?')

    def samples(self, number: int, label: str) -> list[str]:
        want = _words(label)
        settled = ' '.join(self.items[number - 1].musts).lower()
        for _, name, _, values in self.sx_key_table():
            if name == want:
                return [v for v in values if v and v not in settled and (len(v) <= 30)][:2]
        return []

    @_part
    def send(self, questions: list[tuple[int, str, str]], floor: int=6) -> list[tuple[int, str, str]]:
        tool = self.roles['ask']
        sent: list[tuple[int, str, str]] = []
        for number, _, text in questions:
            if self.finished or self.left() <= floor or self.msg_used >= self.msg_limit:
                break
            args = self.sx_message_args(text)
            if not args:
                break
            reply = self.act(tool, args)
            if reply is None:
                break
            answer = self.note_reply(reply, sent, number, text)
            if isinstance(answer, dict) and answer.get('error'):
                break
        return sent

    def note_reply(self, reply, sent, number, text):
        self.msg_used += 1
        answer = reply.get('observation')
        words = self.sx_spoken(answer)
        sent.append((number, text, words))
        self.done_log.append(f'step {self.step}: message to the shopper {text!r} -> reply {words[:300]!r} (cart then: {self.cart_mark()})')
        self.done_steps.append(self.step)
        self.trace.append({'kind': 'ask', 'q': text, 'a': words[:300]})
        return answer

    def sx_take_heard(self, heard: dict[str, Any], told: list[str]) -> None:
        many = len(self.items) > 1
        for entry in _items(heard.get('needs')):
            if not isinstance(entry, dict) or not str(entry.get('need') or '').strip():
                continue
            number = self.entry_item(entry)
            need = str(entry['need']).strip()
            if need not in self.items[number - 1].told:
                self.items[number - 1].told.append(need)
                told.append(f'item {number}: {need}' if many else need)
            if entry.get('points') is True:
                self.add_ref(number, need)
        self.sx_take_changes(heard, told)

    def sx_take_changes(self, heard, told):
        for entry in _items(heard.get('drop')):
            if isinstance(entry, dict) and str(entry.get('property') or '').strip():
                item = self.items[self.entry_item(entry) - 1]
                gone = str(entry['property']).split(':')[0]
                hit = [m for m in item.musts + item.told if m not in item.dropped and _same_property(m.split(':')[0], gone)]
                item.dropped.extend(hit)
                told.extend((f'dropped {m}' for m in hit))
        for entry in _items(heard.get('free')):
            if isinstance(entry, dict) and entry.get('property'):
                number = self.entry_item(entry)
                item = self.items[number - 1]
                item.free.append(str(entry['property']))
                loose = [m for m in item.musts if m not in item.dropped and _same_property(m.split(':')[0], str(entry['property']).split(':')[0])]
                item.dropped.extend(loose)
                told.extend((f'dropped {m}' for m in loose))
        if isinstance(heard.get('budget'), (int, float)) and (not isinstance(heard.get('budget'), bool)) and (heard['budget'] > 0):
            self.budget = heard['budget']

    @_part
    def sx_hear(self, sent: list[tuple[int, str, str]], models: tuple[str, ...]=(LIGHT, HEAVY), sizes: list[int] | None=None) -> dict[str, Any]:
        sizes = (list(sizes or []) + [1] * len(sent))[:len(sent)]
        if max(sizes + [1]) <= 1 and self.quiet_reply(sent):
            self.trace.append({'kind': 'quiet_reply', 'a': sent[0][2][:80]})
            return {}
        self.hear_reads += 1
        prompt = self.sx_hear_prompt(sent, sizes)
        heard = self.ask('hear', prompt, list(models)) or {}
        checked = self.sx_check_heard(sent, prompt[len(HEAR):], heard)
        return checked if isinstance(checked, dict) else heard

    def sx_hear_prompt(self, sent, sizes):
        prompt = HEAR + '\n\nITEMS:\n' + '\n'.join((f'item {n}: {it.name}' for n, it in enumerate(self.items, 1)))
        prompt += '\n\nBUDGET NOW:\n' + (self.budget_text() if self.budget is not None else 'none stated')
        heads = [(f'about item {n}' if n else 'about several items') + (f'; the message asked about {size} things at once' if size > 1 else '') for (n, _, _), size in zip(sent, sizes)]
        prompt += '\n\nQUESTIONS AND ANSWERS:\n' + '\n'.join((f'{i}. ({head}) Q: {q}\nA: {a}' for i, ((_, q, a), head) in enumerate(zip(sent, heads), 1)))
        return prompt

    @_soft(None)
    @_part
    def sx_check_heard(self, sent: list[tuple[int, str, str]], asked: str, heard: dict[str, Any]) -> dict[str, Any]:
        replies = [answer for _, _, answer in sent]

        def sx_by_letters(needs: Any) -> list[dict[str, Any]]:
            unsettled = []
            for entry in _items(needs):
                if not isinstance(entry, dict) or not str(entry.get('need') or '').strip() or entry.get('points') is True:
                    continue
                fixed = _sxreply_limit(str(entry['need']).strip(), replies)
                if fixed:
                    self.trace.append({'kind': 'heard_letters', 'a': ' | '.join(replies)[:200], 'heard': str(entry['need']).strip(), 'now': fixed})
                    entry['need'] = fixed
                else:
                    unsettled.append(entry)
            return unsettled
        unsettled = [e for e in sx_by_letters(heard.get('needs')) if re.search(HEARD_NOT, str(e['need']).partition(':')[2], re.I)]
        if not unsettled or LIGHT not in self.judges():
            return heard
        doubts = self.sx_second_look(unsettled, asked)
        if not doubts:
            return heard
        return self.sx_hear_again(asked, doubts, replies, heard, sx_by_letters)

    def sx_second_look(self, unsettled, asked):
        many = len(self.items) > 1
        listed = [(f'(item {self.entry_item(e)}) ' if many else '') + str(e['need']).strip() for e in unsettled]
        got = self.ask('sense', SENSE + asked + '\n\nREQUIREMENTS THE READER WROTE:\n' + '\n'.join((f'{n}. {text}' for n, text in enumerate(listed, 1)))) or {}
        doubts = []
        for check in _items(got.get('checks')):
            n = _count(check.get('n')) if isinstance(check, dict) else None
            if n is None or not 1 <= n <= len(unsettled):
                continue
            meets, breaks = (check.get('accepts_meets'), check.get('accepts_breaks'))
            if not isinstance(meets, bool) or not isinstance(breaks, bool) or (meets and (not breaks)):
                continue
            doubts.append(f'''- the first reader wrote "{listed[n - 1]}"; asked about it, a second reader said the shopper would {('' if meets else 'not ')}accept a listing with "{str(check.get('meets') or '')[:80]}" and would {('' if breaks else 'not ')}accept one with "{str(check.get('breaks') or '')[:80]}"''')
        self.trace.append({'kind': 'heard_sense', 'needs': listed, 'doubts': len(doubts)})
        return doubts

    def sx_hear_again(self, asked, doubts, replies, heard, sx_by_letters):
        again = self.ask('rehear', REHEAR + HEAR + asked + '\n\nSECOND LOOK:\n' + '\n'.join(doubts)) if HEAVY in self.judges() and (not self.no_credit) else None
        settled = isinstance(again, dict) and isinstance(again.get('needs'), list)
        self.trace.append({'kind': 'heard_doubt', 'a': ' | '.join(replies)[:200], 'doubts': doubts, 'settled': [str(e.get('need')) for e in again['needs'] if isinstance(e, dict)] if settled else None})
        if not settled:
            return heard
        sx_by_letters(again['needs'])
        return {**heard, 'needs': again['needs']}

    @_soft(False)
    def quiet_reply(self, sent: list[tuple[int, str, str]]) -> bool:
        if self.hear_reads < 1:
            return False
        sx_known = self.sx_known_words()
        for _, question, answer in sent:
            asked = re.sub('\\b(?:what|which|would|you|like|for|the|please|tell|me|and|or)\\b', ' ', question, flags=re.I)
            mine = sx_known | _spelled(' '.join(re.findall('[A-Za-z0-9]+', asked)))
            said = _spelled(' '.join(re.findall('[A-Za-z0-9]+', answer)))
            if re.search('\\d', answer) or said & mine or re.search(ASK_WORDS, answer, re.I):
                return False
        return True

    def sx_known_words(self):
        sx_known: frozenset[str] = frozenset()
        for number, item in enumerate(self.items, 1):
            sx_known |= _spelled(item.name) | _spelled(item.shelf or '')
            for need in item.musts + item.told:
                sx_known |= _spelled(' '.join(re.findall('[A-Za-z0-9]+', need.split(':', 1)[0])))
        for label, name, _, _ in self.sx_key_table():
            sx_known |= _spelled(name) | _spelled(label)
        for sx_record in self.full.values():
            for value in (_sxfact_block(sx_record) or {}).values():
                sx_known |= {w for w in _spelled(' '.join(re.findall('[A-Za-z0-9]+', str(value)))) if len(w) >= QUIET_WORD}
        return sx_known

    def sx_spoken(self, observation: Any) -> str:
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

class Chains:

    def _state(self) -> None:
        self._boot_chains = 0
        self.link_tried: set[str] = set()
        self.trail_room: int | None = None
        self.ref_values: dict[str, str] = {}
        self.trails = 0
        self.trail_blocks = 0
        self.refuse_trailed = False
        self.link_checks: dict[str, int] = {}
        self.link_notes: list[str] = []
        self.trail_seen: tuple[int, ...] = ()
        self.trail_mark: tuple[int, ...] | None = None
        self.hold_mark: tuple[int, ...] | None = None
        self.trail_lost: list[str] = []
        self.link_news = 0
        self.link_rows: dict[str, dict[str, Any]] = {}
        self.link_dead: dict[str, list[str]] = {}
        self.link_told: set[str] = set()
        self.link_gone: set[str] = set()
        self.denied: set[str] = set()

    @_part
    def expose_refs(self, ids: list[str], keep: int) -> None:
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
            if self.see(tool, args) is None:
                return
            marks = self.expand_code_shown(ident, code, keep)

    def expand_code_shown(self, ident, code, keep):
        self.trace.append({'kind': 'show_link', 'line': ident, 'code': code})
        marks = self.fit_index()['marks']
        self.open_fact_pages([i for i, mark in marks.items() if mark.get('own') == code], max(keep, self.tail() + self.limits.chain_facts_keep))
        return marks

    def unsatisfied_refs(self, live: Any) -> list[str]:
        return [need for _, need in self.refs if need in live and need not in self.ref_values]

    def refuse_chain_walk(self) -> str:
        live = {need for _, need in self.needs_now()}
        if self.refuse_trailed or self.left() < self.limits.trail_room or self.clock() > self.limits.scan_by or (not self.unsatisfied_refs(live)):
            return ''
        self.refuse_trailed = True
        kept = self.hold_mark
        text, _ = self.trail(self.limits.scan_by)
        self.hold_mark = kept
        return text + 'Search for those values now and buy what fits; end without a purchase only if nothing does.' if text else ''

    def pre_chain_walk(self) -> str:
        live = {need for _, need in self.needs_now()}
        if self.left() < self.limits.trail_room or self.clock() > self.limits.scan_by or (not self.unsatisfied_refs(live)):
            return ''
        kept = (self.trails, self.trail_blocks, self.hold_mark)
        self.trails, self.trail_room = (0, self.limits.early_trails)
        try:
            text, _ = self.trail(self.limits.scan_by)
        finally:
            (self.trails, self.trail_blocks, self.hold_mark), self.trail_room = (kept, None)
        self.trace.append({'kind': 'early_trail', 'left': self.left(), 'values': list(self.ref_values.values())[:3]})
        return text

    def finish_steps(self) -> int:

        if 0:

            pass
        return len(self.unheld_items()) + self.tail() + 3

    def chain_room(self) -> int:

        if 0:

            pass
        live = {need for _, need in self.needs_now()}
        open_items = set(self.unheld_items()) | {number for number, need in self.refs if need in live and need not in self.ref_values}
        return self.left() - self.finish_steps() - 2 * len(open_items)

    def chain_waits(self) -> bool:
        live = {need for _, need in self.needs_now()}
        return not self.cart_ids() and bool(self.unsatisfied_refs(live))

    def chain_mark(self) -> tuple[int, int, int, int]:

        if 0:

            pass
        return (len(self.rows), sum((len(tools) for tools in self.views.values())), len(self.link_notes), self.link_news)

    def trail_due(self) -> bool:

        if 0:

            pass
        mark = self.chain_mark()
        if mark == self.trail_mark:
            return False
        return self.trail_spare() or (mark[:2] != self.trail_seen and self.cost < self.limits.spend_soft and (self.clock() <= self.limits.wind_down))

    def trail_spare(self) -> bool:

        if 0:

            pass
        return self.trails < min(self.limits.trail_cap if self.left() > self.limits.trail_cap_steps else self.limits.trail_cap_tight, self.trail_room or self.limits.trail_cap)

    def trail_text(self, seen: list[str], asked: bool, lost: list[str], pending: list[str]) -> tuple[str, bool]:
        text = ''
        if seen:
            text += '[Aura opened the pages a requirement points at]\n' + '\n'.join(seen[-6:]) + '\n'
        if self.ref_values:
            text += '[values read from the pages requirements point at] ' + '; '.join((f'{k} -> {v}' for k, v in self.ref_values.items())) + '\n'
        if asked:
            self.trail_lost = lost
        lost = [line for line in self.trail_lost if any((line.startswith(p) for p in pending))]
        return self.sx_hold_text(pending, asked, text, lost)

    def sx_hold_text(self, pending, asked, text, lost):
        state = self.chain_mark()
        spare = self.left() - self.finish_steps()
        hold = bool(pending) and state != self.hold_mark and (spare > 0) and (self.clock() <= self.limits.wind_down)
        if pending:
            self.trace.append({'kind': 'chain_open', 'needs': [p[:80] for p in pending[:3]], 'left': self.left(), 'spare': spare, 'room': self.chain_room(), 'asked': asked, 'held': hold})
        if hold:
            self.trail_blocks += 1
            self.hold_mark = state
            text += 'The order counts only after every page a requirement points at has been opened in full (a search row is not enough), following each page that refers to a further listing. Still to find and open: ' + ' | '.join(lost[:3] or pending[:3]) + ". Search for it by its shop's name together with the values its description gives (the shop's other listings of that kind are not it), open the row of that shop whose page shows those values, apply the value its page gives, then check out."
        return (text, hold)

    def trail_chains(self, got: dict[str, Any], pending: list[str], tool: str | None, target: str | None, mark: Any, stop: float | None) -> tuple[list[str], bool, list[str]]:
        reach: list[str] = []
        again = False
        lost = []
        for chain in _items(got.get('chains')):
            if not isinstance(chain, dict):
                continue
            need = next((p for p in pending if p == str(chain.get('need') or '').strip()), None) or (pending[0] if len(pending) == 1 else None)
            if not need:
                continue
            self.trail_mark = mark
            links = [l for l in _items(chain.get('links')) if isinstance(l, dict)]
            ids = [str(l.get('id') or '').strip() for l in links]
            on = [i for i in ids if i] + self.followed(need)
            gap = next((n for n, i in enumerate(ids) if i not in self.rows), None)
            place = next((n for n, i in enumerate(ids) if not self.page_read(i)), len(ids) - 1)
            if need in self.link_rows and self.link_rows[need]['at'] != place:
                del self.link_rows[need]
            about, hole, look, words = self.sx_chain_hole(gap, links, chain, on)
            if look:
                reach += [i for i in dict.fromkeys(look) if i not in reach]
                lost.append(f'{need} -> find {about}')
                continue
            kept = self.sx_walk_kept(need, chain, ids)
            if kept:
                self.ref_values[need] = kept
                self.version += 1
                continue
            if gap is not None and words and tool and target and all((self.page_read(i) for i in ids[:gap])):
                opens, news = self.find_link(need, gap, str(hole.get('about') or ''), words, on)
                if opens or news:
                    reach += [i for i in opens if i not in reach]
                    lost.append(f'{need} -> find {about} (search: {words})')
                    continue
            ended, settled = self.chain_outcome(chain, links, ids)
            if ended and (not settled):
                note, said = self.doubt_wording(ids, links, need)
                if ids[-1] not in self.link_dead.get(need, []):
                    self.dead_end(need, links, ids, note)
                    lost.append(said)
                    self.trace.append({'kind': 'chain_doubt', 'need': need[:80], 'last': ids[-1]})
                    continue
            doubt = self.sx_recheck_links(need, links, ids, stop)
            if doubt is not None:
                again = again or doubt[0]
                reach += [i for i in doubt[1] if i not in reach]
                continue
            if settled and links and all((self.page_read(i) for i in ids)):
                self.ref_values[need] = str(chain['value']).strip()
                self.version += 1
                continue
            if ended:
                if str(chain.get('value') or '').strip():
                    self.ref_values[need] = str(chain['value']).strip()
                    self.version += 1
                else:
                    lost.append(said)
                    self.trace.append({'kind': 'chain_doubt', 'need': need[:80], 'last': ids[-1]})
                continue
            reach = self.closed_or_lost(ids, reach, lost, need, about, words)
        return (reach, again, lost)

    def sx_chain_hole(self, gap, links, chain, on):
        hole = links[gap] if gap is not None else {}
        about = str(hole.get('about') or '') or 'the listing it points at'
        words = str(hole.get('find') or '').strip()
        look = [i for part in links + [chain] for i in (str(x).strip() for x in _items(part.get('open'))) if i in self.rows and i not in on and (not self.page_read(i))]
        return (about, hole, look, words)

    def chain_outcome(self, chain, links, ids):
        settled = chain.get('done') is True and bool(str(chain.get('value') or '').strip())
        ended = bool(links) and all((self.page_read(i) for i in ids)) and (not str(links[-1].get('find') or '').strip())
        return (ended, settled)

    def doubt_wording(self, ids, links, need):

        if 0:

            pass
        before = f'the page of {ids[-2]} points at' if len(ids) >= 2 else 'the requirement describes'
        told = str(links[-1].get('about') or '').strip()
        note = f'{ids[-1]} neither states the value this requirement needs nor names a further listing, so it is not the listing {before}'
        said = f'{need} -> {note}; find and open the listing that matches every part of that description' + (f' ({told[:200]})' if told else '')
        return (note, said)

    def closed_or_lost(self, ids, reach, lost, need, about, words):

        if 0:

            pass
        closed = [i for i in ids if i in self.rows and (not self.page_read(i))]
        if closed:
            reach += [i for i in closed if i not in reach]
        else:
            lost.append(f'{need} -> find {about}' + (f' (search: {words})' if words else ''))
        return reach

    @_soft('')
    def sx_walk_kept(self, need: str, chain: dict[str, Any], ids: list[str]) -> str:
        walk = self.walks.get(need)
        if not walk or walk.end != 'done' or (not walk.ids) or (len(walk.shops) != len(walk.ids)) or (len(walk.said) != len(walk.ids)):
            return ''
        if not all((self.page_read(i) for i in walk.ids)):
            return ''
        if chain.get('done') is True and str(chain.get('value') or '').strip():
            return ''
        at = next((n for n, i in enumerate(ids) if n >= len(walk.ids) or i != walk.ids[n]), None)
        if at is None or at >= len(walk.ids) or ids[at]:
            return ''
        prop = need.split(':', 1)[0].strip() if ':' in need else ''
        sx_spelled = _spelled(prop)
        if not sx_spelled:
            return ''
        for page, shop, said in zip(walk.ids, walk.shops, walk.said):
            if not self.sx_walk_page_holds(page, shop, said, prop):
                return ''
        return self.sx_last_page_value(walk, sx_spelled, prop, need, at)

    def sx_last_page_value(self, walk, sx_spelled, prop, need, at):
        last, shop = (walk.ids[-1], walk.shops[-1])
        sx_record = self.viewed(last) or self.full.get(last)
        block = (_sxfact_block(sx_record) if isinstance(sx_record, dict) else None) or {}
        values = list(dict.fromkeys((str(v).strip().lower() for k, v in block.items() if _names(sx_spelled, _spelled(str(k))) and isinstance(v, (str, int, float)) and (not isinstance(v, bool)) and str(v).strip() and (str(v).strip().lower() not in NO_NAME))))
        if len(values) != 1:
            return ''
        later = _sentences(self.sx_shop_note(last, shop))[1:]
        if any((_mentions(s, prop) or _mentions(s, values[0]) for s in later)):
            return ''
        self.trace.append({'kind': 'trail_kept', 'need': need[:80], 'ids': list(walk.ids), 'set_aside': at, 'value': values[0]})
        return values[0]

    def sx_walk_page_holds(self, page: str, shop: str, said: str, prop: str) -> bool:
        seen = [i for i in self.shop_ids(self.shop_key or '', shop) if self.viewed(i)]
        if not self.note_fit(page, said, shop, seen, prop):
            return False
        tail = self.said_of(said, shop)
        if self.sx_link_check(page, tail, prop):
            return False
        wanted = self.sx_description_words(shop, page, prop, tail)
        text = self.note_self(self.sx_shop_note(page, shop), shop) + ' ' + self.fact_text(page)
        if wanted - _note_words(text):
            return False
        mine = _sxamounts(text)
        return all((any((_sxsame_amount(a, b) and (not a[1] or a[1] == b[1] or _prefix_apart(a[1], b[1])) for b in mine)) for a in _sxamounts(tail)))

    def sx_description_words(self, shop, page, prop, tail):
        vocab = set().union(*(_note_words(' '.join((str(v) for v in (_sxfact_block(r) or {}).values()))) for r in self.full.values()))
        plain = self.record_words('keys') | _note_words(shop) | self.label_words(page) | _note_words(NOTE_POINTING) | _note_words(prop)
        wanted = {w for w in _note_words(tail) & vocab if self.value_word(w)} - plain
        return wanted

    def opened_line(self, ident: str, sx_record: dict[str, Any]) -> str:
        line = _dump(_clip(sx_record, 300))[:1400]
        note = self.sx_shop_note(ident)
        if not note or _dump(_clip(note, 300))[1:-1][:60] in line:
            return line
        lead = {k: v for k, v in sx_record.items() if v == note} or {'note': note}
        return _dump(_clip({**lead, **{k: v for k, v in sx_record.items() if k not in lead}}, 300))[:1400]

    @_soft(list)
    def sx_pair_notes(self, pending: list[str]) -> list[str]:
        lines: list[str] = []
        for need in pending:
            prop = need.partition(':')[0].strip()
            sx_spelled = _spelled(prop)
            if not sx_spelled:
                continue
            pages = [i for i in self.followed(need) if self.page_read(i)] or [i for i in reversed(self.seen_order) if self.page_read(i)][:PAIR_PAGES // 2]
            for ident in pages[-PAIR_PAGES:]:
                sx_record = self.viewed(ident) or self.full.get(ident)
                if not isinstance(sx_record, dict):
                    continue
                self.sx_pair_line(sx_record, sx_spelled, ident, prop, lines)
        return list(dict.fromkeys(lines))[:PAIR_PAGES]

    def sx_pair_line(self, sx_record, sx_spelled, ident, prop, lines):
        values = [str(v).strip() for k, v in (_sxfact_block(sx_record) or {}).items() if _names(sx_spelled, _spelled(str(k))) and isinstance(v, (str, int, float)) and str(v).strip()]
        texts = [t for t in [self.sx_shop_note(ident)] + _strings(sx_record) if len(t.strip()) >= NOTE_MIN]
        said = [s for t in texts for s in _sentences(t) if _mentions(s, prop) or any((_mentions(s, v) for v in values))]
        said = list(dict.fromkeys(said))[:PAIR_SENTENCES]
        if said:
            lines.append(f"{ident} (property {prop}; the page's own value: {', '.join(dict.fromkeys(values[:2])) or 'not stated'}): " + ' | '.join((s[:PAIR_CHARS] for s in said)))

    def sx_trail_prompt(self, pending: list[str]) -> str:
        records = self.sx_trail_records(pending)
        prompt = TRAIL + '\n\nREQUIREMENTS WITH A VALUE ON ANOTHER LISTING:\n' + '\n'.join(pending)
        if self.request:
            prompt += TRAIL_REQUEST + self.request
        pairs = self.sx_pair_notes(pending)
        if pairs:
            prompt += TRAIL_PAIRS + '\n'.join(pairs)
            self.trace.append({'kind': 'trail_pairs', 'lines': len(pairs), 'ids': [p.split(' ', 1)[0] for p in pairs]})
        if self.link_notes:
            prompt += '\n\nCODE CHECKS OF EARLIER LINKS:\n' + '\n'.join(self.link_notes[-4:])
        followed = self.follow_notes(pending)
        if followed:
            prompt += '\n\nCODE FOLLOW OF THE CHAINS (the shop notes were read by code):\n' + '\n'.join(followed)
        tail = '\n\nRECORDS (newest first):\n' + '\n'.join(records)
        prompt += self.sx_rows_note(pending, int(self.limits.prompt_cap * self.thin) - len(prompt) - len(tail))
        return prompt + tail

    def sx_trail_records(self, pending):
        records = []
        first = [i for need in pending for i in self.followed(need, True)]
        for ident in dict.fromkeys(first + list(reversed(self.seen_order))):
            sx_record = self.full.get(ident) or self.rows.get(ident) if self.page_read(ident) else None
            if sx_record and len(records) < 45:
                records.append('OPENED ' + self.opened_line(ident, sx_record))
        for ident in reversed(self.seen_order):
            if len(records) >= 60:
                break
            if not self.page_read(ident) or not (self.full.get(ident) or self.rows.get(ident)):
                records.append('ROW ' + (_dump(_clip(self.full[ident], 120))[:700] if ident in self.full else _dump(_clip(self.rows.get(ident), 80))[:300]))
        return records

    def trail_models(self, prompt: str) -> list[str]:

        if 0:

            pass
        guess = self.heavy_guess(prompt)
        if self.cost + guess <= self.limits.spend_hard:
            return [LIGHT, HEAVY]
        self.trace.append({'kind': 'dear_trail_skipped', 'guess': round(guess, 4), 'cost': round(self.cost, 4)})
        return [LIGHT]

    @_part
    def trail(self, stop: float | None=None, read_by: float | None=None) -> tuple[str, bool]:
        live = {need for _, need in self.needs_now()}
        pending = self.unsatisfied_refs(live)
        tool = self.roles.get('offer') or self.roles.get('open')
        target = self.sx_single_target(tool)
        seen: list[str] = []
        lost: list[str] = []
        asked = False
        if pending and tool and target:
            had = set(self.opened)
            self.follow_chains(pending, stop)
            seen += [f'{i}: ' + self.page_text(i, self.full[i])[:1500] for need in pending for i in self.followed(need) if i in self.full and i not in had]
        while pending and self.trail_due() and (self.cost < self.limits.spend_hard) and (stop is None or self.clock() <= stop) and (read_by is None or self.clock() <= read_by):
            asked, lost, mark, pending, reach = self.ask_trail(pending, tool, target, stop)
            self.sx_open_each(tool, target, reach[:3], lambda ident: bool(tool and target) and (not (self.chain_room() < 1 or self.finished or self.rushed())), lambda ident, page: seen.append(f'{ident}: ' + self.show(page)[:1500]), False, True, lambda: self.limits.group_steps)
            if self.finished or self.chain_mark() == mark:
                break
        text, hold = self.trail_text(seen, asked, lost, pending)
        return (text, hold)

    def ask_trail(self, pending, tool, target, stop):
        self.trails += 1
        mark, asked = (self.chain_mark(), True)
        self.trail_seen = mark[:2]
        prompt = self.sx_trail_prompt(pending)
        got = self.ask('trail', prompt, self.trail_models(prompt)) or {}
        self.trace.append({'kind': 'trail', 'pending': pending, 'got': _clip(got, 150)})
        reach, again, lost = self.trail_chains(got, pending, tool, target, mark, stop)
        pending = [p for p in pending if p not in self.ref_values]
        if again:
            self.link_news += 1
        return (asked, lost, mark, pending, reach)

    def not_maker_keys(self) -> tuple[Any, ...]:
        return (self.id_key, self.sx_category_key(), self.title_key())

    def name_fields(self, ident: str) -> list[tuple[str, str]]:

        if 0:

            pass
        not_names = self.not_maker_keys()
        row = self.rows.get(ident) or {}
        return [(k, v.strip()) for k, v in row.items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and (k not in not_names) and (v.strip().lower() not in NO_NAME)]

    def names_in(self, ident: str, about: str) -> bool:

        if 0:

            pass
        return any((_mentions(about, value) for _, value in self.name_fields(ident)))

    def shop_rows(self, about: str, ids: list[str]) -> list[str]:

        if 0:

            pass
        return [i for i in ids if i not in self.opened and self.names_in(i, about)]

    def opened_shop(self, about: str) -> list[str]:

        if 0:

            pass
        first = {i: n for n, i in enumerate(self.seen_order)}
        return [i for i in sorted(self.opened, key=lambda i: (first.get(i, len(first)), i)) if self.names_in(i, about)]

    def link_parts(self, about: str) -> list[str]:
        text = re.sub('\\s+', ' ', (about or '').lower())
        text = re.sub('\\b(?:or|and) the listing (?:that|its) page (?:directs|sends) (?:you )?(?:forward )?to\\b.*$', '', text)
        parts = [p.strip(' .;:()') for p in re.split(',|;|\\bwith\\b|\\band\\b|\\bwhere\\b', text)]
        return [p for p in parts if re.search('[a-z]{3,}|\\d', p)]

    def sx_link_values(self, ident: str) -> list[str]:
        sx_record = self.full.get(ident) or self.rows.get(ident) or {}
        out: list[str] = []
        title = self.title_key()
        for key, value in list(sx_record.items()) + list((_sxfact_block(sx_record) or {}).items()):
            if key in (self.id_key, title) or not isinstance(value, (str, int, float)) or isinstance(value, bool):
                continue
            self.value_pieces(value, out)
        return list(dict.fromkeys(out))

    def value_pieces(self, value, out):

        if 0:

            pass
        for piece in re.split('[;,|/]', str(value)) + [str(value)]:
            piece = re.sub('\\s+', ' ', piece.strip().lower())
            if 2 <= len(piece) <= 40 and piece not in NO_NAME and (piece not in ('yes', 'no', 'true', 'false', 'new')):
                out.append(piece)

    def link_fit(self, ident: str, about: str) -> tuple[int, int, list[str]]:
        parts = self.link_parts(about)
        values = self.sx_link_values(ident)
        missing = [part for part in parts if not any((_mentions(part, value) for value in values))]
        return (len(parts) - len(missing), len(parts), missing)

    @_soft('')
    def link_said(self, need: str, ids: list[str], at: int) -> str:
        if 0:
            pass
        if at <= 0:
            return need.split(':', 1)[1] if ':' in need else need
        return self.note_naming(ids, at)

    def note_naming(self, ids, at):
        before = ids[at - 1]
        note = self.sx_shop_note(before) if before and self.viewed(before) else ''
        own = {v.lower() for _, v in self.name_fields(before)}
        names = [v for _, v in self.name_fields(ids[at]) if v.lower() not in own] or [v for _, v in self.name_fields(ids[at])]
        return ' '.join((s for s in _sentences(note) if any((_mentions(s, n) for n in names))))

    @_soft(list)
    def sx_link_check(self, ident: str, said: str, wanted: str) -> list[str]:
        roots = lambda text: [root for root in (next(iter(_note_words(word)), '') for word in re.findall('[a-z0-9]+', str(text).lower())) if root]
        block = _sxfact_block(self.full.get(ident) or {}) or {}
        want = _spelled(wanted)
        keys: dict[tuple[str, ...], list[tuple[str, str]]] = {}
        for key, value in block.items():
            name = tuple(roots(_words(str(key))))
            if name and (not _names(want, _spelled(_words(str(key))))) and str(value).strip() and (str(value).strip().lower() not in NO_NAME):
                keys.setdefault(name, []).append((str(key), str(value).strip()))
        return self.sx_parts_unshown(said, roots, keys)

    def sx_parts_unshown(self, said, roots, keys):
        sx_others = self.record_words('keys')
        out: list[str] = []
        for part in self.link_parts(said):
            sx_spoken, held, amounts = (roots(part), _note_words(part), _sxamounts(part))
            places = {name: next((n for n in range(len(sx_spoken) - len(name) + 1) if tuple(sx_spoken[n:n + len(name)]) == name), None) for name in keys}
            named = [name for name in keys if places[name] is not None and set(sx_spoken) != set(name)]
            for name in named:
                place = places[name]
                if any((set(name) < set(other) for other in named)):
                    continue
                beside = sx_spoken[max(0, place - 1):place] + sx_spoken[place + 1:place + 2]
                if len(name) == 1 and any((root in sx_others and root not in name for root in beside)):
                    continue
                shown = False
                for _, value in keys[name]:
                    pieces = [value] + re.split('[;,|/]', value)
                    shown = shown or any((_sxsame_amount(a, b) for a in _sxamounts(value) for b in amounts)) or any((_note_words(piece) and _note_words(piece) <= held for piece in pieces))
                if not shown:
                    key, value = keys[name][0]
                    out.append(f'the description says "{part[:80]}", this record shows {key}: {value[:60]}')
        return out

    def sx_recheck_links(self, need: str, links: list[dict[str, Any]], ids: list[str], stop: float | None) -> tuple[bool, list[str]] | None:
        spare = lambda: self.link_checks.get(need, 0) < self.limits.link_checks

        def noted(text: str) -> None:

            if 0:

                pass
            self.link_checks[need] = self.link_checks.get(need, 0) + 1
            self.link_notes.append(text)
        other = self.sx_follow_check(need, ids) if spare() else None
        if other:
            noted(f'Code check: {other[0]} is not a link of this chain; {other[1]} is the listing of that shop whose own note restates the description, so {other[1]} is the link.')
            self.trace.append({'kind': 'follow_check', 'named': other[0], 'link': other[1]})
            return (True, [])
        if self.follow_adopt(need, ids):
            self.follow_chains([need], stop)
            return (True, [])
        fixed = self.link_fix(need, links, ids) if spare() else ''
        if fixed:
            noted(fixed)
            return (True, [])
        return self.weigh_links(need, ids, links)

    def weigh_links(self, need, ids, links):
        wanted = need.split(':', 1)[0] if ':' in need else ''
        told = False
        for at, ident in enumerate(ids):
            if not ident or ident not in self.full or (not self.trail_spare()):
                continue
            said = self.link_said(need, ids, at) or (_sentences(str(links[at].get('about') or '')) or [''])[0]
            lines = [line for line in self.sx_link_check(ident, said, wanted) if f'{need}|{ident}|{line}' not in self.link_told]
            if lines:
                self.link_told.update((f'{need}|{ident}|{line}' for line in lines))
                self.link_notes.append(f'Code check of {ident}, for you to judge: ' + '; '.join(lines[:3]) + f'. Whether {ident} is the listing meant is yours to say: name it again when it is, another listing or "find" when it is not.')
                self.trace.append({'kind': 'link_check', 'named': ident, 'shows': lines[:3]})
                told = True
        return (True, []) if told else None

    def sx_link_known(self, need: str, about: str, words: str, on: set[str]) -> str:
        values = self.sx_search_values(about, words)
        for ident in self.opened_shop(about):
            if ident in on or f'known|{need}|{ident}' in self.link_told:
                continue
            stack, leaves = ([self.full.get(ident) or self.rows.get(ident) or {}], [])
            while stack:
                node = stack.pop()
                if isinstance(node, (dict, list)):
                    stack += list(node.values()) if isinstance(node, dict) else node
                else:
                    leaves.append(str(node))
            text = ' '.join(leaves).lower()
            if values and all((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', text) for v in values)):
                self.link_told.add(f'known|{need}|{ident}')
                self.link_notes.append(f'Code check: {ident} is an opened page of a shop this description names, and its record holds every word of your search ("{words[:120]}"). When it is the listing meant, give its id for that link; when it is not, give "find" again and the search is run.')
                self.trace.append({'kind': 'link_known', 'id': ident})
                return ident
        return ''

    def sx_search_values(self, about, words):
        not_names = self.not_maker_keys()
        named = {w for ident in self.shop_rows(about, list(self.rows)) + self.opened_shop(about) for k, v in (self.rows.get(ident) or {}).items() if isinstance(v, str) and len(v.strip()) <= 40 and (k not in not_names) and (v.strip().lower() not in NO_NAME) for w in re.findall('[a-z0-9]{3,}', v.lower())}
        values = {w for w in re.findall('[a-z0-9]+', (words or about).lower()) if len(w) >= 3 or w.isdigit()} - named - {'the', 'and', 'with', 'from', 'that', 'comes', 'listing', 'page', 'its', 'for', 'of'}
        return values

    def link_shop(self, about: str, words: str, skip: set[str]) -> str:
        for text in (words, about):
            found = self.sx_shop_named(text, skip)
            if found:
                return found[1]
        return next(iter(self.sx_shop_words('find ' + words, skip)), '')

    def unit_kin(self, unit: str, other: str) -> bool | None:
        under = self.units_by_key()
        if any((unit in units and other in units for units in under.values())):
            return True
        sx_known = set().union(*under.values()) if under else set()
        return False if unit in sx_known and other in sx_known else None

    def units_by_key(self):
        under: dict[frozenset[str], set[str]] = {}
        for sx_record in self.full.values():
            for key, value in (_sxfact_block(sx_record) or {}).items():
                under.setdefault(frozenset(_note_words(_words(str(key)))), set()).update((u for _, u in _sxamounts(value) if u))
        return under

    def sx_link_spellings(self, words: str, texts: list[str]) -> list[str]:
        low = ' '.join(words.lower().split())
        out: list[str] = []
        for written, amount in _amount_texts(low):
            forms = self.other_forms(texts, written, amount)
            up = self.unit_up(amount[1]) if amount[0] >= 1000 else ''
            if up and self.unit_kin(up, amount[1]):
                forms.append(f'{amount[0] / 1000:g}{up}')
            out += [low.replace(written, form) for form in dict.fromkeys(forms)]
        return [query for query in dict.fromkeys(out) if query != low]

    def other_forms(self, texts, written, amount):
        forms: list[str] = []
        for text in texts:
            forms += [other for other, got in _amount_texts(text) if other != written and _sxsame_amount(amount, got) and (got[1] == amount[1] or (_prefix_apart(got[1], amount[1]) and self.unit_kin(got[1], amount[1]) is not False))]
        return forms

    def sx_link_drops(self, words: str, keep: str) -> list[str]:
        tokens = self.amount_tokens(words)
        rows = [_text_words(_dump(row)) for row in self.rows.values()]
        held = [sum((1 for have in rows if set(re.findall('[a-z0-9]+', token.lower())) <= have)) for token in tokens]
        order = sorted(range(len(tokens)), key=lambda n: (held[n], -n))
        out = [' '.join((t for m, t in enumerate(tokens) if m != n)) for n in order if tokens[n].lower() != keep.lower()]
        return [query for query in dict.fromkeys(out) if query.strip() and query.strip().lower() != keep.lower()]

    def amount_tokens(self, words):

        if 0:

            pass
        tokens: list[str] = []
        for part in words.split():
            if tokens and re.fullmatch('\\d[\\d.,/]*', tokens[-1]) and _amount_texts(tokens[-1] + ' ' + part):
                tokens[-1] += ' ' + part
            else:
                tokens.append(part)
        return tokens

    def pages_seen(self, tool: str, args: dict[str, Any], seen: Any) -> tuple[list[str], bool]:
        ids = [i for i, _ in self.gather_records(seen)]
        walked = {self.call_mark(tool, args)}
        while True:
            more = self.next_page(tool, args, seen)
            if not more:
                return (ids, True)
            mark = self.call_mark(tool, more)
            if mark in walked or mark not in self.read_calls:
                return (ids, False)
            walked.add(mark)
            args, seen = (more, self.read_calls[mark])
            ids += [i for i, _ in self.gather_records(seen) if i not in ids]

    def link_query(self, query: str, shop_on: bool=False) -> tuple[list[str], int | None, bool] | None:
        plan = self.value_template()
        if not plan or not query.strip():
            return None
        tool, base, field = plan
        faults: list[str] = []
        args = _shape({**base, field: query.strip()}, self.schemas.get(tool), 'args', faults)
        if faults:
            return None
        if self.call_mark(tool, args) not in self.read_calls:
            if self.chain_room() < 2 or self.finished or self.rushed():
                return None
        seen, args = self.shop_search(query)
        if seen is None or args is None:
            return None
        first = [i for i, _ in self.gather_records(seen)]
        page = self.paging(tool, seen)
        if shop_on:
            ids, whole = self.read_shop_on(query, page, tool, args, seen)
            return (ids, page[0] if page else None, whole)
        return self.sx_read_further(page, first, tool, args, seen, query)

    def read_shop_on(self, query, page, tool, args, seen):
        cap, keep = (self.limits.link_shop_pages, self.limits.link_shop_keep)
        event = {'kind': 'link_shop_on', 'words': query[:80], 'count': page[0] if page else None, 'room': self.chain_room()}
        self.trace.append(event)
        took, _ = self.sx_read_on(tool, args, seen, lambda spent: spent < cap and self.chain_room() > keep and (not self.rushed()))
        ids, whole = self.pages_seen(tool, args, seen)
        event.update({'read': len(ids), 'pages': took, 'whole': whole})
        return (ids, whole)

    def sx_read_further(self, page, first, tool, args, seen, query):
        more = -(-(page[0] - len(first)) // len(first)) if page and first and (page[0] > len(first)) else 0
        fits = more <= self.chain_room() - 1
        deeper = 0 if fits or not more else min(more, self.deep_room())
        took, _ = self.sx_read_on(tool, args, seen, lambda spent: (fits or spent < deeper) and (not self.rushed()))
        if deeper:
            self.deep_read += took
            self.trace.append({'kind': 'link_pages', 'words': query[:80], 'count': page[0] if page else None, 'more': more, 'room': deeper, 'pages': took})
        ids, whole = self.pages_seen(tool, args, seen)
        return (ids, page[0] if page else None, whole)

    def link_try(self, entry: dict[str, Any], query: str, on: set[str], way: str) -> list[str]:
        got = self.link_query(query, way == 'shop')
        if got is None:
            return []
        ids, count, whole = got
        return self.sx_keep_try(query, ids, on, entry, count, way, whole)

    def sx_keep_try(self, query, ids, on, entry, count, way, whole):
        key = ' '.join(query.lower().split())
        fresh = [i for i in ids if i not in on and i not in entry['ids'] and (not self.page_read(i))]
        if key not in entry['tries']:
            self.trace.append({'kind': 'link_search', 'words': query[:80], 'rows': ids[:4], 'found': count, 'read': len(ids), 'way': way})
        entry['tries'][key] = (count if isinstance(count, int) else len(ids), len(ids), whole)
        entry['ids'] += fresh
        return fresh

    @_soft(lambda: ([], False))
    def find_link(self, need: str, at: int, about: str, words: str, chain: list[str]) -> tuple[list[str], bool]:
        if not self.value_template() or need in self.link_gone:
            return ([], False)
        entry = self.link_rows.get(need)
        if not entry or entry['at'] != at:
            entry = self.link_rows[need] = {'at': at, 'about': about, 'tries': {}, 'ids': []}
        entry['about'] = about or entry['about']
        on = set(chain) | set(self.link_dead.get(need, []))
        had = (len(entry['tries']), len(entry['ids']))
        if self.trail_spare() and self.sx_link_known(need, about, words, on):
            return ([], True)
        name = self.link_shop_name(about, words, chain, at)
        single = bool(name)
        if single:
            if f'single|{need}|{name}' not in self.link_told:
                self.link_told.add(f'single|{need}|{name}')
                self.trace.append({'kind': 'link_shop_named', 'need': need[:80], 'shop': name, 'words': words[:80]})
            fresh, last = (self.link_try(entry, name, on, 'shop'), name)
        else:
            fresh, last = (self.link_try(entry, words, on, 'named'), words)
        fresh, last = self.sx_wider_tries(fresh, single, name, words, entry, on, last)
        news = (len(entry['tries']), len(entry['ids'])) != had
        if news:
            self.link_news += 1
            self.trace.append({'kind': 'link_rank', 'about': about[:120], 'ranked': [(i, self.link_fit(i, about)[0]) for i in self.link_order([i for i in entry['ids'] if not self.page_read(i)], about + ' ' + need)[:4]]})
        shown = entry['tries'].get(' '.join(last.lower().split()))
        return ([fresh[0]] if len(fresh) == 1 and shown is not None and shown[2] else [], news)

    def link_shop_name(self, about, words, chain, at):

        if 0:

            pass
        name = self.link_shop(about, words, {v.lower() for i in chain for _, v in self.name_fields(i)})
        name = self.link_shop(about, words, {v.lower() for i in chain[:at] for _, v in self.name_fields(i)}) or name
        return name

    def sx_wider_tries(self, fresh, single, name, words, entry, on, last):
        if not fresh and (not single):
            texts = [_dump(self.full.get(i) or self.rows.get(i) or {}) for i in self.rows if name and any((v.lower() == name.lower() for _, v in self.name_fields(i)))]
            for query in self.sx_link_spellings(words, texts):
                fresh, last = (self.link_try(entry, query, on, 'spelled'), query)
                if fresh:
                    break
        if not fresh and name and (not single):
            fresh, last = (self.link_try(entry, name, on, 'shop'), name)
        listed = entry['tries'].get(' '.join(name.lower().split())) if name else None
        if not single and (not fresh and (not name) or (listed is not None and (not listed[2]))):
            for query in self.sx_link_drops(words, name):
                if self.chain_room() < 2 and ' '.join(query.lower().split()) not in entry['tries']:
                    break
                got = self.link_try(entry, query, on, 'dropped')
                if got:
                    fresh, last = (got, query)
                    break
        return (fresh, last)

    @_soft(None)
    def dead_end(self, need: str, links: list[dict[str, Any]], ids: list[str], note: str) -> None:
        last, at = (ids[-1], len(ids) - 1)
        tried = self.link_dead.setdefault(need, [])
        if last in tried:
            return
        tried.append(last)
        self.link_notes.append(note + '.')
        self.sx_shop_of_dead_end(links, need, at, ids, tried, last)

    def sx_shop_of_dead_end(self, links, need, at, ids, tried, last):
        about = str(links[-1].get('about') or '').strip()
        entry = self.link_rows.get(need)
        if not entry or entry['at'] != at:
            entry = self.link_rows[need] = {'at': at, 'about': about, 'tries': {}, 'ids': []}
        on = set(ids) | set(tried) | set(self.followed(need))
        said = self.link_said(need, ids, at) + ' ' + about
        for key, name in [(k, v) for k, v in self.name_fields(last) if _mentions(said, v)][:1]:
            self.link_try(entry, name, on, 'shop')
            mine = [i for i in self.shop_ids(key, name) if i not in on and (not self.page_read(i))]
            entry['ids'] = [i for i in entry['ids'] if i in mine] + [i for i in mine if i not in entry['ids']]
        self.link_news += 1

    def link_order(self, ids: list[str], said: str) -> list[str]:

        if 0:

            pass
        return sorted(ids, key=lambda i: (0 if self.same_amounts(said, i) else 1, -self.link_fit(i, said)[0]))

    def same_amounts(self, said: str, ident: str) -> list[tuple[str, str]]:
        text = _dump(self.rows.get(ident) or {})
        return [(written, other) for written, amount in _amount_texts(said) for other, got in _amount_texts(text) if other != written and _sxsame_amount(amount, got) and (got[1] == amount[1] or (_prefix_apart(got[1], amount[1]) and self.unit_kin(got[1], amount[1]) is not False))]

    @_soft('')
    def sx_rows_note(self, pending: list[str], room: int) -> str:
        heads: list[str] = []
        lists: list[list[str]] = []
        for need in pending:
            entry = self.link_rows.get(need)
            if not entry or not (entry['tries'] or entry['ids']):
                continue
            self.sx_rows_block(need, entry, heads, lists)
        if not heads:
            return ''
        left = _fit_lists(lists, room - len(TRAIL_ROWS) - len(TRAIL_PICK) - sum((len(head) + 60 for head in heads)))
        if any(left):
            self.trace.append({'kind': 'trail_rows_left_off', 'rows': left})
        blocks = [head + '\n' + '\n'.join(lines + ([f'({gone} more rows were found and are not listed here)'] if gone else [])) for head, lines, gone in zip(heads, lists, left)]
        return TRAIL_ROWS + '\n'.join(blocks) + TRAIL_PICK

    def sx_rows_block(self, need, entry, heads, lists):
        off = set(self.link_dead.get(need, []))
        rows = [i for i in entry['ids'] if i in self.rows and i not in off and (not self.page_read(i))]
        ran = '; '.join((f'"{query}": ' + ('no row' if not count else f'{count} rows, ' + ('all read' if whole or read >= count else f'{read} read')) for query, (count, read, whole) in entry['tries'].items()))
        said = entry['about'] + ' ' + need
        lines = []
        for ident in self.link_order(rows, said):
            same = self.same_amounts(said, ident)
            lines.append('ROW ' + _dump(_clip(self.rows[ident], 160))[:600] + (f' [it shows {same[0][1]}: the same amount as the {same[0][0]} described]' if same else ''))
        head = f"{need[:160]} | link {entry['at'] + 1}" + (f" ({entry['about'][:200]})" if entry['about'] else '') + (' | searched ' + ran if ran else ' | rows seen of its shop')
        heads.append(head)
        lists.append(lines if lines else ['(every row found has its page opened: see the OPENED records)'])

class _Shop:

    def __init__(self) -> None:
        self.next: Any = ''
        self.pages = 0
        self.total: int | None = None
        self.size = 0
        self.blind = False
        self.reach = 0
        self.tried: set[str] = set()
        self.live: set[str] = set()

    @property
    def ended(self) -> bool:
        if 0:
            pass
        return self.next is None and (not self.blind)

class _Walk:

    def __init__(self, need: str) -> None:
        self.pointer = need
        self.ids: list[str] = []
        self.shops: list[str] = []
        self.sure: list[bool] = []
        self.said: list[str] = []
        self.open: list[str] = []
        self.end = ''

class _Sweep:

    def __init__(self, pointer: str, about: str, name: str, key: str, shop: _Shop, keep: int, lean: bool, start: int, hold: int):
        self.pointer, self.about, self.name, self.key, self.shop = (pointer, about, name, key, shop)
        self.keep, self.lean, self.start, self.hold = (keep, lean, start, hold)
        self.sx_clear_reads()
        self.vq: str | None = None
        self.vrows: list[str] = []
        self.vnext: Any = ''
        self.vdone = False
        self.sure = ''
        self.picked = ''
        self.judged: tuple[str, ...] | None = None

    def sx_clear_reads(self):
        self.whole: bool | str | None = None
        self.asks: list[tuple[int, int, list[str]]] | None = None
        self.plan: list[tuple[int, int, list[str]]] = []
        self.query: list[str] = []
        self.listed: list[str] | None = None
        self.hits = 0
        self.asked = 0
        self.views = 0
        self.learnt = False
        self.probed: set[str] = set()
        self.passed: list[str] = []
        self.on = ''
        self.reopened = 0

class Follow:

    def _state(self) -> None:
        self._boot_follow = 0
        self.walks: dict[str, _Walk] = {}
        self.walk_links = -1
        self.pointer_checked: set[str] = set()
        self.follow_spent = 0
        self.shop_key: str | None = None
        self.shop_lists: dict[str, _Shop] = {}
        self.shop_tried: set[str] = set()
        self.shop_ranked = False
        self.fix_tried: set[str] = set()
        self.word_cache: tuple[int, set[str]] = (-1, set())
        self.unit_cache: tuple[int, dict[str, list[float]]] = (-1, {})
        self.values_widen = False

    def record_words(self, kind: str) -> set[str]:
        if kind == 'units':
            return set(self.unit_sizes())
        if self.word_cache[0] != len(self.full):
            self.word_cache = (len(self.full), set().union(*(_note_words(' '.join((str(k).replace('_', ' ') for k in _sxfact_block(sx_record) or {}))) for sx_record in self.full.values())))
        return self.word_cache[1]

    def unit_sizes(self) -> dict[str, list[float]]:
        if self.unit_cache[0] != len(self.full):
            sizes: dict[str, list[float]] = {}
            for sx_record in self.full.values():
                for value in (_sxfact_block(sx_record) or {}).values():
                    for number, unit in _sxamounts(value):
                        if unit:
                            sizes.setdefault(unit, []).append(number)
            self.unit_cache = (len(self.full), sizes)
        return self.unit_cache[1]

    def unit_up(self, unit: str) -> str:

        if 0:

            pass
        sizes = self.unit_sizes()
        middle = lambda numbers: sorted(numbers)[len(numbers) // 2]
        larger = [u for u in sizes if _prefix_apart(u, unit) and (unit not in sizes or middle(sizes[u]) < middle(sizes[unit]))]
        return min(larger, key=lambda u: (middle(sizes[u]), u)) if larger else ''

    def amount_word(self, word: str) -> bool:

        if 0:

            pass
        hit = re.fullmatch('\\d+([a-z]*)', word)
        return bool(hit) and (not hit.group(1) or bool(_note_words(hit.group(1)) & self.record_words('units')))

    def value_word(self, word: str) -> bool:

        if 0:

            pass
        return len(word) > 1 and (not self.amount_word(word)) and (word not in self.record_words('units'))

    def fact_text(self, ident: str) -> str:
        return ' '.join((str(v) for v in (_sxfact_block(self.viewed(ident) or {}) or {}).values()))

    def fact_words(self, ident: str) -> set[str]:

        if 0:

            pass
        return _note_words(self.fact_text(ident))

    def label_words(self, ident: str) -> set[str]:
        cat_key = self.sx_category_key()
        return _note_words((self.rows.get(ident) or {}).get(cat_key) or '') if cat_key else set()

    def sx_shop_note(self, ident: str, name: str='') -> str:
        sx_record = self.viewed(ident)
        if not isinstance(sx_record, dict):
            return ''
        names = [name] if name else [v for k, v in self.name_fields(ident) if self.shop_key in (None, k)]
        skip = set(self.not_maker_keys()) | set(self.row_keys)
        texts: list[str] = []

        def walk(node: Any, depth: int) -> None:
            if isinstance(node, dict) and depth < 4:
                for key, value in node.items():
                    if depth or key not in skip:
                        walk(value, depth + 1)
            elif isinstance(node, list) and depth < 4:
                for value in node:
                    walk(value, depth + 1)
            elif isinstance(node, str) and len(node.strip()) >= NOTE_MIN:
                texts.append(node.strip())
        walk(sx_record, 0)
        return next((t for t in texts if any((_mentions(t, n) for n in names))), '')

    def note_self(self, note: str, shop: str) -> str:
        kept: list[str] = []
        skip = {shop.lower()}
        for at, sentence in enumerate(_sentences(note)):
            if at and (self.sx_shop_named(sentence, skip) or self.sx_shop_words(sentence, skip)):
                break
            if NOTE_ELSE not in sentence.lower():
                kept.append(re.sub("(?i)\\b(?:and |but )?(?:(?:is|are|was|does) ?)?(?:not\\b|n't)[^,.;]*", ' ', sentence))
        return ' '.join(kept)

    def said_of(self, pointer: str, shop: str) -> str:

        if 0:

            pass
        low = pointer.lower()
        if not shop or shop.lower() not in low:
            return ' , ' + pointer
        at = low.find(shop.lower())
        after = re.sub("^'s\\b", '', pointer[at + len(shop):])
        if any((pointer == need for _, need in self.refs)):
            return ' , ' + after
        return self.head_and_after(pointer, at, after)

    def head_and_after(self, pointer, at, after):

        if 0:

            pass
        words = re.findall("[A-Za-z0-9.'/-]+", pointer[:at])[-HEAD_WORDS:]
        if len(words) >= 2 and words[-2].lower() in ('from', 'by'):
            words = words[:-2]
        return ' '.join(words) + ' , ' + after

    def sx_note_match(self, ident: str, pointer: str, shop: str, ids: list[str], about: str) -> dict[str, Any] | None:
        note = self.sx_shop_note(ident, shop)
        if not note:
            return None
        text = self.note_self(note, shop)
        tail = self.said_of(pointer, shop)
        said, have = (_note_words(tail), _note_words(text))
        given, plain = self.given_words(shop, ident, ids, said)
        amounts, mine = (_sxamounts(tail), _sxamounts(text))
        block = _sxfact_block(self.viewed(ident) or {}) or {}
        facts = _sxamounts(' '.join((str(v) for v in block.values())))
        met = [any((_sxsame_amount(a, b) for b in mine)) for a in amounts]
        near = [hit or any((_sxsame_amount(a, b) for b in facts if b[1] or not a[1])) for a, hit in zip(amounts, met)]
        stated, theirs, told = self.sx_own_stated(about, text, block, ident, plain, said, amounts)
        ranks = any((w in NOTE_COUNTS.split() for w in re.findall('[a-z]+', tail.lower())))
        return {'given': given, 'held': given & have, 'amounts': amounts, 'met': met, 'near': near, 'ranks': ranks, 'cover': told / (len(stated) + len(theirs)) if stated or theirs else 1.0}

    def given_words(self, shop, ident, ids, said):
        values = set(self.shop_lists[shop.lower()].live if shop.lower() in self.shop_lists else ())
        for other in dict.fromkeys([ident] + list(ids)):
            values |= self.fact_words(other) or _note_words(self.note_self(self.sx_shop_note(other, shop), shop))
        plain = self.record_words('keys') | _note_words(shop) | self.label_words(ident) | _note_words(NOTE_POINTING)
        given = {w for w in said & values if self.value_word(w)} - plain
        return (given, plain)

    def sx_own_stated(self, about, text, block, ident, plain, said, amounts):
        wanted = _note_words(about)
        first = (_sentences(text) or [''])[0]
        rest = ' '.join((part for part in re.split(',|\\band\\b|\\bwith\\b', first) if not (wanted and wanted <= _note_words(part))))
        asked = ' '.join((str(v) for k, v in block.items() if wanted and wanted <= _note_words(str(k).replace('_', ' '))))
        theirs = [b for b in _sxamounts(rest) if not any((_sxsame_amount(b, c) for c in _sxamounts(asked)))]
        own = self.fact_words(ident)
        stated = {w for w in (_note_words(rest) & own if own else _note_words(rest)) if self.value_word(w)} - plain - _note_words(asked)
        told = len(stated & said) + sum((1 for b in theirs if any((_sxsame_amount(a, b) for a in amounts))))
        return (stated, theirs, told)

    def sx_note_denies(self, ident: str, pointer: str, shop: str) -> set[str]:
        note = self.sx_shop_note(ident, shop)
        if not note:
            return set()
        tail = self.said_of(pointer, shop)
        said = _note_words(tail)
        plain = self.record_words('keys') | _note_words(shop) | self.label_words(ident) | _note_words(NOTE_POINTING)
        plain |= {w for span in re.findall("(?i)(?:\\bnot\\b|n't)([^,.;]*)", tail) for w in _note_words(span)}
        out = self.spans_denied(shop, note, said, plain)
        out = self.facts_denied(tail, ident, said, out)
        if out and ident not in self.denied:
            self.denied.add(ident)
            self.trace.append({'kind': 'note_denies', 'id': ident, 'shop': shop, 'words': sorted(out)[:6]})
        return out

    def spans_denied(self, shop, note, said, plain):
        out: set[str] = set()
        skip = {shop.lower()}
        for at, sentence in enumerate(_sentences(note)):
            if at and (self.sx_shop_named(sentence, skip) or self.sx_shop_words(sentence, skip)):
                break
            for span in re.findall("(?i)(?:\\bnot\\b|n't)([^,.;]*)", sentence):
                out |= {w for w in _note_words(span) & said if self.value_word(w)} - plain
        return out

    def facts_denied(self, tail, ident, said, out):
        negated = {w for span in re.findall("(?i)(?:\\bnot\\b|n't)([^,.;]*)", tail) for w in _note_words(span)}
        for key, value in (_sxfact_block(self.viewed(ident) or {}) or {}).items():
            words = _note_words(_words(str(key)))
            if str(value).strip().lower() in ('no', 'false') and words and (words <= said) and (not words & negated):
                out |= words
        return out

    def note_fit(self, ident: str, pointer: str, shop: str, ids: list[str], about: str) -> bool:
        if self.sx_note_denies(ident, pointer, shop):
            return False
        got = self.sx_note_match(ident, pointer, shop, ids, about)
        if not got or got['ranks'] or (not (got['given'] or got['amounts'])):
            return False
        return got['held'] == got['given'] and all(got['near']) and (got['cover'] >= NOTE_COVER)

    def note_sure(self, ident: str, pointer: str, shop: str) -> bool:
        note = self.sx_shop_note(ident, shop)
        if not note or self.sx_note_denies(ident, pointer, shop):
            return False
        tail = re.split(SURE_CUT, self.said_of(pointer, shop))[0]
        plain = self.record_words('keys') | _note_words(shop) | self.label_words(ident) | _note_words(NOTE_POINTING)
        said = {w for w in _note_words(tail) if self.value_word(w)} - plain
        return bool(said) and said <= _note_words(self.note_self(note, shop))

    @staticmethod
    def sx_link_about(pointer: str, shop: str) -> str:
        at = pointer.find(shop)
        if at < 0:
            at = pointer.lower().find(shop.lower())
        if at < 0:
            return pointer
        start = max(pointer.rfind('. ', 0, at) + 2, pointer.rfind('; ', 0, at) + 2, 0)
        pre = pointer[start:at]
        low = pre.lower()
        cut = max(low.rfind(' the '), low.rfind(' look to'), low.rfind(' by '), low.rfind(' from '), low.rfind('go by'), 0)
        rest = pointer[at + len(shop):]
        hit = re.search(LINK_CUT, rest)
        return (pre[cut:] + pointer[at:at + len(shop)] + (rest[:hit.start()] if hit else rest)).strip(' ,.-–')

    @_soft(None)
    def sx_link_pick(self, pointer: str, shop: str, key: str, need: str) -> str | None:
        viewed = [i for i in self.shop_ids(key, shop) if self.viewed(i) and self.sx_shop_note(i, shop)][:self.limits.link_pick_rows]
        if not viewed or self.cost >= self.limits.spend_hard or self.rushed():
            return None
        lines = self.listing_lines(viewed, shop)
        prop = need.split(':', 1)[0].strip() if ':' in need else 'value'
        about = self.sx_link_about(pointer, shop)
        prompt = LINK_PICK + f'\n\nREQUIREMENT: the {prop} of the product to buy is read from another listing.\nTHE LISTING TO FIND, as described: {about}\nSHOP: {shop}\n\nLISTINGS READ:\n' + '\n'.join(lines)
        got = self.ask('link_pick', prompt) or {}
        pick = str(got.get('id') or '').strip()
        pick = pick if pick in viewed else ''
        self.trace.append({'kind': 'link_pick', 'shop': shop, 'rows': len(viewed), 'pick': pick, 'why': str(got.get('why') or '')[:120]})
        return pick

    def listing_lines(self, viewed, shop):
        title, label = (self.title_key(), self.sx_category_key())
        lines = []
        for ident in viewed:
            sx_record = self.viewed(ident) or {}
            row = self.rows.get(ident) or {}
            lines.append(_dump({'id': ident, 'title': str(row.get(title) or '')[:160] if title else '', 'category': row.get(label) if label else '', 'facts': _sxfact_block(sx_record) or {}, 'seller_note': self.sx_shop_note(ident, shop)})[:1500])
        return lines

    def sx_note_pick(self, ids: list[str], pointer: str, shop: str, about: str, wide: bool=False) -> tuple[list[str], list[str]]:
        noted = [i for i in ids if self.sx_shop_note(i, shop) and (not self.sx_note_denies(i, pointer, shop))]
        if len(noted) <= 1:
            return (list(noted), noted)
        got, score = self.sx_note_scores(pointer, shop, ids, about, noted)
        top = [i for i in noted if score[i] == max(score.values())]
        if len(top) > 1:
            near = {i: sum(got[i].get('near') or []) for i in top}
            top = [i for i in top if near[i] == max(near.values())]
        if wide and len(top) == 1:
            close = [i for i in noted if i != top[0] and score[i] > NOTE_MARGIN * score[top[0]]]
            top = top + close if close or score[top[0]] <= 0 else top
        return (top, noted)

    def sx_note_scores(self, pointer, shop, ids, about, noted):
        got = {i: self.sx_note_match(i, pointer, shop, ids, about) or {} for i in noted}
        has = {i: set(got[i].get('held') or ()) | {f'#{n}' for n, hit in enumerate(got[i].get('met') or []) if hit} for i in noted}
        counts: dict[str, int] = {}
        for i in noted:
            for word in has[i]:
                counts[word] = counts.get(word, 0) + 1
        score = {i: round(sum((1.0 / counts[w] for w in sorted(has[i]))), 6) for i in noted}
        return (got, score)

    def note_holds(self, ident: str, shop: str, forms: list[str]) -> bool:
        text = self.note_self(self.sx_shop_note(ident, shop), shop) + ' ' + self.fact_text(ident)
        words, amounts = (_note_words(text), _sxamounts(text))
        for form in forms:
            said = _sxamounts(form)
            if all((any((_sxsame_amount(a, b) for b in amounts)) for a in said)) if said else _note_words(form) <= words:
                return True
        return False

    def next_pointer(self, note: str, skip: set[str], about: str='') -> str:
        named = [s for s in _sentences(note) if self.sx_shop_named(s, skip) or self.sx_shop_words(s, skip)]
        wanted = _note_words(about)
        return next((s for s in named if wanted and wanted <= _note_words(s)), named[0] if named else '')

    def same_pointer(self, note: str, shop: str) -> str:

        if 0:

            pass
        pointing = _note_words(NOTE_POINTING)
        for at, sentence in enumerate(_sentences(note)):
            kept = re.sub("(?i)\\b(?:and |but )?(?:(?:is|are|was|does) ?)?(?:not\\b|n't)[^,.;]*", ' ', sentence)
            if at and NOTE_ELSE not in kept.lower() and _mentions(kept, shop) and _note_words(kept.lower().replace(shop.lower(), ' ')) & pointing:
                return sentence
        return ''

    def same_link(self, walk: _Walk, page: str, shop: str, key: str, about: str) -> str:
        pointer = self.same_pointer(self.sx_shop_note(page, shop), shop)
        if not pointer:
            return ''
        start = self.step
        link = self.close_same_link(shop, key, walk, page, pointer, about, start)
        steps = self.step - start
        self.follow_spent += steps
        onward = self.take_same_link(link, walk, shop, pointer, about)
        self.trace.append({'kind': 'next_pointer', 'shop': shop, 'from': page, 'link': link, 'steps': steps, 'onward': bool(onward), 'pointer': pointer[:120]})
        return onward

    def close_same_link(self, shop, key, walk, page, pointer, about, start):
        state = self.shop_lists.get(shop.lower()) or _Shop()
        link = ''
        while not self.finished and (not self.rushed()):
            ids = [i for i in self.shop_ids(key, shop) if i not in walk.ids and i != page]
            viewed = [i for i in ids if self.viewed(i)]
            fits = [i for i in viewed if self.note_fit(i, pointer, shop, viewed, about)]
            top = self.sx_note_pick(fits, pointer, shop, about)[0] if len(fits) > 1 else fits
            if len(top) == 1:
                link = top[0]
                break
            unread = [i for i in ids if not self.viewed(i) and i not in state.tried]
            room = self.walk_budget(self.step - start)
            if fits or room < 1:
                break
            if not unread and state.next not in (None, '') and (state.pages < self.limits.shop_pages):
                self.shop_page(shop, state)
                continue
            batch = self.row_rank(unread, pointer)[:self.side_room()]
            state.tried.update(batch)
            if not batch or not self.view_batch(batch, self.tail() + self.chain_keep() - 1):
                break
        return link

    def take_same_link(self, link, walk, shop, pointer, about):
        onward = ''
        if link:
            walk.ids.append(link)
            walk.shops.append(shop)
            walk.sure.append(False)
            walk.said.append(pointer)
            self.page_view(link)
            onward = self.next_pointer(self.sx_shop_note(link, shop), self.walked_names(walk), about)
        else:
            walk.end, walk.pointer = ('lost', pointer)
        return onward

    def sx_shop_named(self, text: str, skip: set[str]) -> tuple[str, str] | None:
        low = str(text or '').lower()
        best: tuple[int, int, str, str] | None = None
        for ident in self.seen_order:
            for key, value in self.name_fields(ident):
                if value.lower() in skip:
                    continue
                hit = re.search('(?<![a-z0-9])' + re.escape(value.lower()) + '(?![a-z0-9])', low)
                if hit and str(text)[hit.start():hit.start() + 1].isupper():
                    rank = (0 if key == self.shop_key else 1, hit.start(), key, value)
                    best = rank if best is None or rank[:2] < best[:2] else best
        return (best[2], best[3]) if best else None

    def sx_shop_words(self, text: str, skip: set[str]) -> list[str]:
        plain = self.plain_names()
        stop = NOTE_STOP.split()
        found: list[tuple[int, int, str]] = []
        for hit in re.finditer('(?<![A-Za-z0-9])[A-Z][A-Za-z]{3,}(?![A-Za-z0-9])', str(text or '')):
            word = hit.group(0)
            low = word.lower()
            if low in skip or low in plain or low in stop or (low in self.shop_tried):
                continue
            cued, starts = self.sx_cued_word(text, hit, stop)
            if cued or not starts:
                found.append((0 if cued else 1, hit.start(), word))
        return list(dict.fromkeys((w for _, _, w in sorted(found))))

    def plain_names(self):
        cat_key = self.sx_category_key()
        plain: set[str] = set()
        for row in self.rows.values():
            plain |= set(re.findall('[a-z]+', str(row.get(cat_key) or '').lower())) if cat_key else set()
        for item in self.items:
            plain |= set(re.findall('[a-z]+', (item.name + ' ' + (item.shelf or '')).lower()))
        return plain

    def sx_cued_word(self, text, hit, stop):
        before = text[:hit.start()].rstrip()
        starts = not before or before[-1] in '.!?:'
        last = before.lower().split()[-2:]
        cued = text[hit.end():hit.end() + 2] == "'s" or last[-1:] in (['from'], ['by']) or (len(last) == 2 and last[0] in ('from', 'by') and (last[1] not in stop) and last[1].isalpha())
        return (cued, starts)

    def shop_ids(self, key: str, value: str) -> list[str]:

        if 0:

            pass
        return [i for i in self.seen_order if str((self.rows.get(i) or {}).get(key) or '').strip().lower() == value.lower()]

    @_part
    def shop_search(self, query: str, page: tuple[str, Any] | None=None) -> tuple[Any, dict[str, Any] | None]:
        if 0:
            pass
        plan = self.value_template()
        if not plan or not query.strip():
            return (None, None)
        tool, base, field = plan
        faults: list[str] = []
        args = _shape({**base, field: query.strip(), **({page[0]: page[1]} if page else {})}, self.schemas.get(tool), 'args', faults)
        if faults:
            return (None, None)
        return self.search_once(tool, args)

    def search_once(self, tool, args):

        if 0:

            pass
        mark = self.call_mark(tool, args)
        if mark in self.read_calls:
            return (self.read_calls[mark], args)
        reply = self.see(tool, args)
        if reply is None:
            return (None, None)
        seen = reply.get('observation')
        return (seen, args)

    def shop_page(self, name: str, shop: _Shop) -> list[str]:
        plan = self.value_template()
        seen, args = self.shop_search(name, shop.next or None)
        if seen is None or args is None:
            shop.next = None
            return []
        rows = [i for i, _ in self.gather_records(seen)]
        self.sx_count_page(plan, seen, shop, rows)
        return rows

    def sx_count_page(self, plan, seen, shop, rows):
        page = self.paging(plan[0], seen) if plan else None
        shop.pages += 1
        shop.total = page[0] if page else shop.total
        shop.size = max(shop.size, page[1] if page else 0)
        shop.blind = shop.blind or (page is None and bool(rows))
        shop.reach = (self.store_reach(plan[0], seen) if plan else 0) or shop.reach
        shop.next = (page[2], page[3]) if page and page[3] is not None and rows else None

    def chain_keep(self) -> int:

        if 0:

            pass
        return max(1, self.left() - self.tail() - self.chain_room())

    def sweep_caps(self, sweep: _Sweep | None) -> tuple[int, int, int]:

        if 0:

            pass
        if sweep is not None and getattr(sweep, 'vdone', False):
            return (self.limits.values_shop_steps, self.limits.values_follow_steps, self.limits.values_shop_pages)
        return (self.limits.shop_steps, self.limits.follow_steps, self.limits.shop_pages)

    def walk_budget(self, spent: int, keep: int | None=None, sweep: _Sweep | None=None) -> int:
        if keep is None:
            keep = self.chain_keep()
        shop_steps, follow_steps, _ = self.sweep_caps(sweep)
        return min(shop_steps - spent, follow_steps - self.follow_spent, self.left() - self.tail() - keep)

    def side_room(self) -> int:

        if 0:

            pass
        side, many = (self.roles.get('compare'), self.compare_target())
        if not side or not many or self.compare_facts() is False:
            return 1
        shown, whole = (self.tool_keys.get(side), self.tool_keys.get(self.roles.get('offer') or self.roles.get('open') or ''))
        if shown and whole and (not whole <= shown):
            return 1
        return max(1, self.compare_room())

    @_part
    def view_one(self, tool: str | None, ident: str, keep: int) -> Any:
        target = self.sx_single_target(tool) if tool else None
        if not tool or not target or self.left() <= keep or self.finished:
            return None
        reply = self.open_ids(tool, target, ident, True)
        if reply is None:
            return None
        seen = reply.get('observation')
        return seen if seen is not None else {}

    def page_view(self, ident: str, keep: int | None=None) -> bool:

        if 0:

            pass
        tool = self.roles.get('offer') or self.roles.get('open')
        if not tool or tool in self.views.get(ident, ()) or ident not in self.rows:
            return False
        return self.view_one(tool, ident, self.tail() + 2 if keep is None else keep) is not None

    def facts_view(self, ident: str, keep: int) -> bool:
        tool = self.facts_tool()
        if not tool or tool == (self.roles.get('offer') or self.roles.get('open')) or _sxfact_block(self.viewed(ident) or {}) or ((tool, ident) in self.factless):
            return False
        seen = self.view_one(tool, ident, keep)
        if isinstance(seen, dict) and self.ident(seen):
            self.note_facts(tool, bool(_sxfact_block(seen)))
        return seen is not None

    @_part
    def view_batch(self, ids: list[str], keep: int) -> int:
        if 0:
            pass
        before = self.step
        room = self.side_room()
        batch = [i for i in ids if i in self.rows][:room]
        side, many = (self.roles.get('compare'), self.compare_target())
        if self.finished or self.rushed() or self.left() <= keep:
            return 0
        return self.open_batch(side, many, room, batch, before, keep)

    def open_batch(self, side, many, room, batch, before, keep):
        if side and many and (room > 1) and (len(batch) >= 2):
            reply = self.open_ids(side, many, batch, True)
            if reply is not None:
                seen = reply.get('observation')
                rows = self.gather_records(seen)
                if rows:
                    self.compare_ok = max(self.compare_ok, len(rows))
                    if any((_sxfact_block(r) for _, r in rows)):
                        self.note_facts(side, True)
                    return self.step - before
                self.compare_bad = min(self.compare_bad or 999, len(batch))
        if batch:
            self.page_view(batch[0], keep)
        return self.step - before

    def row_rank(self, ids: list[str], pointer: str) -> list[str]:

        if 0:

            pass
        said = _note_words(pointer)
        score = {i: len(said & _note_words(' '.join((str(v) for v in (self.rows.get(i) or {}).values() if isinstance(v, str))))) for i in ids}
        return sorted(ids, key=lambda i: -score[i])

    def sx_ask_plan(self, pointer: str, name: str, key: str, about: str) -> list[tuple[int, int, list[str]]]:
        tail = self.said_of(pointer, name)
        sx_labels, mine, titles, values = self.shop_word_sets(key, name)
        keys, units, stop = (self.record_words('keys'), self.record_words('units'), NOTE_STOP.split())
        rows = [_note_words(' '.join((str(v) for v in (self.rows.get(ident) or {}).values() if isinstance(v, str)))) for ident in mine]
        shared = set.intersection(*rows) if len(rows) >= 3 else set()
        plain = sx_labels | shared | _note_words(name) | _note_words(NOTE_POINTING) | _note_words(about)
        ranked: list[tuple[int, int, list[str]]] = []
        at = 0
        for chunk in re.split(',|;|\\(|\\)|:|\\band\\b|\\bwith\\b|\\bin\\b|\\bfor\\b|\\.\\s', tail.lower()):
            words = [w for w in re.findall('[a-z0-9]+', chunk) if w not in stop and w != 's']
            stems = {w: next(iter(_note_words(w)), w) for w in words}
            named = any((stems[w] in keys and stems[w] not in plain for w in words))
            after: set[str] = set()
            for hit in re.finditer('(?<![a-z0-9.])(\\d+(?:\\.\\d+)?)([ -]?)([a-z]{1,4})?(?![a-z])', chunk):
                digits, forms, gap, unit = self.sx_number_forms(hit, stems, units, words, after)
                at += 1
                ranked.append((0 if digits >= 3 or (unit and (not gap)) else 1 if digits == 2 else 3, at, forms))
            for word in words:
                if stems[word] in plain or stems[word] in keys or stems[word] in units or (word in after) or self.amount_word(word):
                    continue
                at += 1
                ranked.append((0 if any((c.isdigit() for c in word)) else 1 if stems[word] in values else 2 if named or stems[word] in titles else 3, at, [word]))
        return self.first_of_forms(ranked)

    def shop_word_sets(self, key, name):
        sx_labels, titles, values = (set(), set(), set())
        title_key = self.title_key()
        mine = self.shop_ids(key, name)
        for ident in mine:
            sx_labels |= self.label_words(ident)
            titles |= _note_words((self.rows.get(ident) or {}).get(title_key) or '') if title_key else set()
            values |= self.fact_words(ident)
        return (sx_labels, mine, titles, values)

    def sx_number_forms(self, hit, stems, units, words, after):
        number, gap, unit = (hit.group(1), hit.group(2), hit.group(3) or '')
        sx_known = bool(unit) and stems.get(unit, unit) in units
        unit = unit if sx_known or (unit and gap and (len(unit) <= 3) and (unit in words)) else ''
        after.add(unit)
        up = self.unit_up(stems.get(unit, unit)) if unit and float(number) >= 1000 else ''
        digits = len(number.replace('.', ''))
        forms = [number + unit, number] if unit and (not gap) else [number, f'{float(number) / 1000:g}{up}'] if up else [number] + ([number + unit] if unit else [])
        return (digits, forms, gap, unit)

    def first_of_forms(self, ranked):

        if 0:

            pass
        seen: set[str] = set()
        out: list[tuple[int, int, list[str]]] = []
        for rank, place, forms in sorted(ranked, key=lambda r: r[:2]):
            if forms[0] not in seen:
                seen.add(forms[0])
                out.append((rank, place, forms))
        return out

    def sx_shop_sweep(self, pointer: str, skip: set[str], about: str, keep: int | None=None, lean: bool=False) -> dict[str, Any] | None:
        if keep is None:
            keep = self.chain_keep()
        start = self.step
        hold = self.tail() + keep - 1
        shop = self.sx_shop_named(pointer, skip)
        for name in [shop[1]] if shop else self.sx_shop_words(pointer, skip)[:self.limits.shop_probes]:
            state = self.shop_lists.setdefault(name.lower(), _Shop())
            sweep = _Sweep(pointer, about, name, '', state, keep, lean, start, hold)
            if self.finished or self.sweep_room(sweep) < 2:
                break
            key = self.name_key(state, name, shop)
            if key is None:
                self.shop_tried.add(name.lower())
                continue
            sweep.key = key
            while not self.finished and self.sx_sweep_look(sweep):
                pass
            ids = self.shop_ids(key, name)
            viewed = [i for i in ids if self.viewed(i)]
            best, noted, passed = self.sweep_best(sweep, pointer, name, about, ids, viewed)
            listed = state.ended and (not isinstance(state.total, int) or len(ids) >= state.total)
            ended = state.ended and len(viewed) == len(ids)
            if not noted and (not shop) and ended:
                self.shop_tried.add(name.lower())
                continue
            if noted:
                self.shop_key = key
            steps = self.step - start
            self.follow_spent += steps
            got = {'shop': name, 'key': key, 'best': best, 'noted': noted, 'passed': bool(passed), 'all': ended and listed, 'sure': bool(passed) and ended and listed, 'steps': steps, 'picked': sweep.picked, 'judged': sweep.judged}
            self.trace.append({'kind': 'shop_sweep', **got, 'best': best[:3], 'noted': noted[:6], 'listings': len(ids), 'total': state.total, 'viewed': len(viewed), 'whole': bool(sweep.whole), 'asked': sweep.asked, 'words': sweep.query[:4]})
            return got
        self.follow_spent += self.step - start
        return None

    def name_key(self, state, name, shop):

        if 0:

            pass
        rows = self.shop_page(name, state) if state.next == '' else []
        key = shop[0] if shop else next((k for i in rows for k, v in self.name_fields(i) if v.lower() == name.lower()), None)
        return key

    def sweep_best(self, sweep, pointer, name, about, ids, viewed):
        passed = self.sx_note_pick(sweep.passed, pointer, name, about)[0] if len(sweep.passed) > 1 else sweep.passed
        best, noted = (passed, [i for i in ids if self.sx_shop_note(i, name)]) if passed else self.sx_note_pick(viewed, pointer, name, about, True)
        return (best, noted, passed)

    def sweep_room(self, sweep: _Sweep) -> int:
        spent = self.step - sweep.start
        return min(self.walk_budget(spent, sweep.keep, sweep), self.limits.fix_steps - spent if sweep.lean else self.sweep_caps(sweep)[0])

    def walk_keep(self) -> int:
        return max(0, self.closing_keep() + self.limits.item_reserve * len(self.unheld_items()) - self.tail())

    def walk_room(self, sweep: _Sweep, low: bool) -> int:
        spent = self.step - sweep.start
        keep = min(sweep.keep, self.walk_keep()) if low and (not sweep.lean) and (self.walk_links >= 1) else sweep.keep
        return min(self.walk_budget(spent, keep, sweep), self.limits.fix_steps - spent if sweep.lean else self.sweep_caps(sweep)[0] - spent)

    def note_unread(self, ids: list[str], name: str) -> list[str]:
        tool = self.roles.get('offer') or self.roles.get('open')
        if not tool or not self.sx_single_target(tool):
            return []
        shown = {tool, self.roles.get('compare') or tool}
        read = {i for t, i in self.facts_seen if t not in shown}
        return [i for i in ids if i in read and i in self.rows and (not self.views.get(i, set()) & shown) and (not self.sx_shop_note(i, name))]

    def walk_cost(self, sweep: _Sweep) -> int | None:
        shop = sweep.shop
        if shop.blind:
            return None
        ids = self.shop_ids(sweep.key, sweep.name)
        bare = set(self.note_unread(ids, sweep.name))
        seen = [i for i in ids if self.viewed(i) and i not in bare]
        return self.sx_rest_cost(shop, ids, sweep, seen)

    def sx_rest_cost(self, shop, ids, sweep, seen):
        total = shop.total if isinstance(shop.total, int) else len(ids)
        total = min(total, max(shop.reach, len(ids))) if shop.reach else total
        pages = -(-max(0, total - len(ids)) // max(1, shop.size or 1))
        if pages and (shop.next is None or shop.pages + pages > self.sweep_caps(sweep)[2]):
            return None
        return pages + -(-max(0, total - len(seen)) // max(1, self.side_room()))

    def sx_walk_start(self, sweep: _Sweep, why: str) -> bool:
        if self.side_room() > 1 and why != 'listed':
            return True
        cost = self.walk_cost(sweep)
        room = self.walk_room(sweep, why != 'listed')
        fits = cost is not None and cost >= 1 and (cost * self.limits.follow_ahead <= room if why == 'listed' else cost <= room)
        self.trace.append({'kind': 'walk_start' if why == 'listed' else 'walk_cost', 'shop': sweep.name, 'why': why, 'cost': cost, 'room': room, 'fits': fits, 'left': self.left()})
        return fits

    def walk_on(self, sweep: _Sweep) -> bool:
        low = self.walk_keep()
        if sweep.on or sweep.lean or sweep.keep <= low or self.finished or self.rushed():
            return False
        guard = 'passed' if sweep.passed else 'first link' if self.walk_links < 1 else ''
        if guard:
            sweep.on = 'guard'
            self.trace.append({'kind': 'steps_guard', 'shop': sweep.name, 'why': guard, 'left': self.left()})
            return False
        return self.sx_walk_under_reserve(sweep, low)

    def sx_walk_under_reserve(self, sweep, low):
        room = self.walk_room(sweep, True)
        cost = self.walk_cost(sweep) if sweep.whole else 2
        sweep.on = 'on' if cost is not None and 1 <= cost <= room else 'short'
        self.trace.append({'kind': 'walk_on', 'shop': sweep.name, 'mode': str(sweep.whole), 'cost': cost, 'room': room, 'keep': low, 'on': sweep.on == 'on', 'left': self.left()})
        if sweep.on != 'on':
            return False
        sweep.keep, sweep.hold = (low, self.tail() + low - 1)
        return True

    def sx_reopen_note(self, sweep: _Sweep, ids: list[str]) -> bool:
        if sweep.lean or sweep.reopened >= self.limits.reopen_notes or self.sweep_room(sweep) < 1:
            return False
        best, hits = self.sx_best_bare_row(ids, sweep)
        if not best or hits[best] < 1:
            return False
        sweep.reopened += 1
        sweep.shop.tried.add(best)
        done = self.page_view(best, sweep.hold)
        self.trace.append({'kind': 'reopen_note', 'shop': sweep.name, 'row': best, 'hits': hits[best], 'done': done, 'left': self.left()})
        return done

    def sx_best_bare_row(self, ids, sweep):
        bare = [i for i in self.note_unread(ids, sweep.name) if i not in sweep.shop.tried]
        plain = self.record_words('keys') | _note_words(sweep.name) | _note_words(NOTE_POINTING)
        said = {w for w in _note_words(self.said_of(sweep.pointer, sweep.name)) if self.value_word(w)} - plain
        hits = {i: len(said & self.fact_words(i)) for i in bare}
        best = max(bare, key=lambda i: hits[i], default='')
        return (best, hits)

    def sx_sweep_look(self, sweep: _Sweep) -> bool:
        name, shop = (sweep.name, sweep.shop)
        room = self.side_room()
        ids = self.shop_ids(sweep.key, name)
        seen = [i for i in ids if self.viewed(i)]
        sweep.passed = [i for i in seen if self.note_fit(i, sweep.pointer, name, seen, sweep.about)]
        unread = [i for i in ids if not self.viewed(i) and i not in shop.tried]
        total = shop.total if isinstance(shop.total, int) else len(ids)
        total = min(total, max(shop.reach, len(ids))) if shop.reach else total
        complete = shop.ended and total <= len(ids) and (not unread)
        self.sx_first_mode(sweep, shop, room, name, ids, total)
        if sweep.whole == 'values':
            if sweep.sure or sweep.picked:
                sweep.passed = [sweep.sure or sweep.picked]
                return False
            if self.sweep_room(sweep) < 1 and (not self.walk_on(sweep)):
                return False
            return self.sx_sweep_values(sweep, ids)
        if sweep.whole is None and self.store_mode == 'single' and (not shop.blind) and (not complete) and self.sx_walk_start(sweep, 'single'):
            sweep.whole = 'first'
            self.trace.append({'kind': 'sweep_first', 'shop': name, 'listed': len(ids), 'total': total, 'reach': shop.reach})
        self.sx_mode_by_cost(sweep, total, ids, shop, seen, room, complete)
        if sweep.passed and (complete or sweep.whole == 'first') or (self.sweep_room(sweep) < 1 and (not self.walk_on(sweep))):
            return False
        if not sweep.passed and self.sx_reopen_note(sweep, ids):
            return True
        if sweep.whole == 'first':
            bare = [i for i in self.note_unread(ids, name) if i not in shop.tried and i not in unread]
            walk = unread + bare if self.store_mode == 'single' else self.row_rank(unread + bare, sweep.pointer)
            return self.sx_sweep_first(sweep, walk, room)
        if sweep.whole:
            return self.sx_sweep_whole(sweep, unread, room, complete or (not unread and total <= len(ids)))
        return self.sx_sweep_cheap(sweep, ids, seen, unread, room)

    def sx_first_mode(self, sweep, shop, room, name, ids, total):
        if sweep.whole is None and (not sweep.lean) and (not shop.blind) and (room > 1):
            sweep.whole = 'first'
            self.trace.append({'kind': 'sweep_first', 'shop': name, 'why': 's1', 'listed': len(ids), 'total': total, 'reach': shop.reach})
        if sweep.whole is None and (not sweep.lean) and (not shop.blind) and (room <= 1) and self.limits.values_first and (not sweep.vdone):
            sweep.whole = 'values'
            self.trace.append({'kind': 'sweep_first', 'shop': name, 'why': 'values', 'listed': len(ids), 'total': total, 'reach': shop.reach})

    def sx_mode_by_cost(self, sweep, total, ids, shop, seen, room, complete):
        if sweep.whole is None:
            pages = -(-max(0, total - len(ids)) // max(1, shop.size or 1))
            cost = pages + -(-max(0, total - len(seen)) // room)
            reach = shop.pages + pages <= self.sweep_caps(sweep)[2] and (not shop.blind)
            sweep.whole = reach and (cost <= self.limits.view_cap or (not sweep.lean and room > 1 and (self.sweep_room(sweep) >= max(cost + 2, self.limits.follow_ahead * cost))))
            if not sweep.whole and (not sweep.lean) and (room == 1) and (self.store_mode != 'single') and (not self.id_ordered()) and shop.ended and (not complete) and self.sx_walk_start(sweep, 'listed'):
                sweep.whole = 'first'

    def values_query(self, sweep: _Sweep) -> str:
        name = sweep.name
        words = self.about_words(name, sweep)
        cat = self.sx_category_key()
        sx_labels: set[str] = set()
        for row in self.rows.values() if cat else ():
            sx_labels |= {w for w in re.split('[\\s&,/]+', str(row.get(cat) or '').lower()) if w}
        sx_labels -= {'and', 'or', 'of'}
        kind, vals = self.sx_kind_and_values(sx_labels, words)
        return ' '.join([name] + kind + vals) if vals else ''

    def about_words(self, name, sweep):
        about = re.sub('(?i)' + re.escape(name) + "'s\\b", name, self.sx_link_about(sweep.pointer, name))
        toks = [t.strip('.,;:()\'"') for t in re.findall("[A-Za-z0-9][A-Za-z0-9.\\-'/&]*", about)]
        whole = lambda t: re.search('(?i)(?<![a-z0-9])' + re.escape(t) + '(?![a-z0-9])', sweep.pointer) is not None
        words = [t for t in toks if t and t.lower() != name.lower() and whole(t)]
        return words

    def sx_kind_and_values(self, sx_labels, words):
        keys = self.record_words('keys')
        number = lambda t: any((c.isdigit() for c in t))
        named = lambda t: t.lower() in sx_labels or t.lower().rstrip('s') in sx_labels
        kind = [t for t in words if named(t) and (not number(t))][:1]
        vals: list[str] = []
        for at, t in enumerate(words):
            low = t.lower()
            if t in kind or low in VALUE_FILL or (not number(t) and (named(t) or low + 's' in sx_labels or low + 'es' in sx_labels)):
                continue
            after = at > 0 and number(words[at - 1])
            if not number(t) and (not after) and _note_words(low) and (_note_words(low) <= keys):
                continue
            if low not in (v.lower() for v in vals):
                vals.append(t)
        vals = vals[:self.limits.values_words]
        return (kind, vals)

    def sx_sweep_values(self, sweep: _Sweep, ids: list[str]) -> bool:
        name, shop = (sweep.name, sweep.shop)
        fresh = lambda i: not self.viewed(i) and i not in shop.tried
        why = 'read'
        if sweep.vq is None and (self.values_widen or self.store_mode == 'single'):
            sweep.vq, why = ('', 'widens' if self.values_widen else 'single')
        elif sweep.vq is None:
            sweep.vq = self.values_query(sweep)
            self.trace.append({'kind': 'values_query', 'shop': name, 'words': sweep.vq[:100]})
            why = 'none'
        if sweep.vq:
            todo = [i for i in sweep.vrows if fresh(i)]
            if todo:
                return self.values_open(sweep, todo[0])
            if sweep.vnext is not None:
                own, rows, seen = self.values_page(sweep, name, shop)
                if own:
                    return True
                why = 'stop' if seen is not None else 'no read'
                if seen is not None:
                    self.trace.append({'kind': 'values_stop', 'shop': name, 'rows': len(rows)})
        sweep.vq, sweep.vdone, sweep.whole = ('', True, None)
        self.trace.append({'kind': 'values_end', 'shop': name, 'why': why, 'opened': len([i for i in sweep.vrows if self.viewed(i)])})
        return True

    def values_page(self, sweep, name, shop):
        seen, _ = self.shop_search(sweep.vq, sweep.vnext or None)
        plan = self.value_template()
        rows = [i for i, _ in self.gather_records(seen)] if seen is not None else []
        page = self.paging(plan[0], seen) if plan and seen is not None else None
        sweep.vnext = (page[2], page[3]) if page and page[3] is not None and rows else None
        own = [i for i in rows if str((self.rows.get(i) or {}).get(sweep.key) or '').strip().lower() == name.lower()]
        sweep.vrows += [i for i in own if i not in sweep.vrows]
        count = page[0] if page and isinstance(page[0], int) else len(rows)
        widen = isinstance(shop.total, int) and count > shop.total and (len(rows) >= 3) and (rows == sorted(rows)) and (len(own) < len(rows))
        if widen:
            self.values_widen, sweep.vnext = (True, None)
            self.trace.append({'kind': 'values_widen', 'shop': name, 'count': count, 'total': shop.total, 'own': len(own)})
        return (own, rows, seen)

    def values_open(self, sweep: _Sweep, ident: str) -> bool:

        if 0:

            pass
        sweep.shop.tried.add(ident)
        if not self.view_batch([ident], sweep.hold):
            return False
        self.values_judge(sweep, ident)
        return True

    def values_judge(self, sweep: _Sweep, ident: str) -> None:

        if 0:

            pass
        name, pointer = (sweep.name, sweep.pointer)
        opened = [i for i in self.shop_ids(sweep.key, name) if self.viewed(i)]
        fits = self.note_fit(ident, pointer, name, opened, sweep.about)
        if fits and self.note_sure(ident, pointer, name):
            sweep.sure = ident
            self.trace.append({'kind': 'values_sure', 'shop': name, 'id': ident})
            return
        return self.ask_pick(ident, name, pointer, fits, sweep)

    def ask_pick(self, ident, name, pointer, fits, sweep):
        if not self.sx_shop_note(ident, name) or self.sx_note_denies(ident, pointer, name):
            return
        if not fits and len(self.pick_rows(name, sweep.key)) < 2:
            self.trace.append({'kind': 'values_wait', 'shop': name, 'id': ident})
            return
        pick = self.sx_link_pick(pointer, name, sweep.key, f'{sweep.about}: ' if sweep.about else '')
        if pick:
            sweep.picked = pick
        elif pick == '':
            sweep.judged = self.pick_rows(name, sweep.key)

    def pick_rows(self, shop: str, key: str) -> tuple[str, ...]:
        return tuple([i for i in self.shop_ids(key, shop) if self.viewed(i) and self.sx_shop_note(i, shop)][:self.limits.link_pick_rows])

    def pointed_rows(self, ids: list[str], pointer: str) -> list[str]:

        if 0:

            pass
        said = _note_words(pointer)
        named = [i for i in ids if self.label_words(i) and self.label_words(i) <= said]
        return named if any((self.label_words(i) for i in ids)) else list(ids)

    def sx_sweep_first(self, sweep: _Sweep, unread: list[str], room: int) -> bool:
        shop = sweep.shop
        more = shop.next is not None and shop.pages < self.sweep_caps(sweep)[2]
        batch, rest = self.first_batch(unread, sweep, room, more)
        if not batch and more:
            self.shop_page(sweep.name, shop)
            return True
        batch = batch or rest[:room]
        if not batch:
            return False
        shop.tried.update(batch)
        return bool(self.view_batch(batch, sweep.hold))

    def first_batch(self, unread, sweep, room, more):

        if 0:

            pass
        first = self.pointed_rows(unread, sweep.pointer)
        rest = [i for i in unread if i not in first]
        batch = first[:room] if first and (len(first) >= room or not more) else []
        if batch and len(batch) < room and (not more):
            batch += rest[:room - len(batch)]
        return (batch, rest)

    def sx_sweep_whole(self, sweep: _Sweep, unread: list[str], room: int, complete: bool) -> bool:
        shop = sweep.shop
        more = shop.next is not None and shop.pages < self.sweep_caps(sweep)[2]
        if unread and (len(unread) >= room or not more):
            shop.tried.update(unread[:room])
            return bool(self.view_batch(unread[:room], sweep.hold))
        if more:
            self.shop_page(sweep.name, shop)
            return True
        if complete:
            return False
        sweep.whole = False
        return True

    def sx_sweep_cheap(self, sweep: _Sweep, ids: list[str], seen: list[str], unread: list[str], room: int) -> bool:
        name, shop, pointer = (sweep.name, sweep.shop, sweep.pointer)
        if sweep.asks is None and (sweep.passed or sweep.learnt or seen):
            sweep.asks = self.sx_ask_plan(pointer, name, sweep.key, sweep.about)
            sweep.plan = list(sweep.asks)
        doubt = None
        if sweep.passed:
            doubt = self.doubted_ask(name, sweep)
            if not doubt or sweep.asked >= self.limits.shop_asks or self.sweep_room(sweep) < 2 or self.shop_ranked:
                return False
            sweep.asks = [doubt] + [entry for entry in sweep.asks if entry is not doubt]
        if not sweep.learnt and (not seen):
            sweep.learnt = True
            batch = self.row_rank(unread, pointer)[:room]
            if batch:
                shop.tried.update(batch)
                if not self.view_batch(batch, sweep.hold):
                    return False
                self.facts_view(batch[0], sweep.hold)
                return True
        if sweep.asks is None:
            sweep.asks = self.sx_ask_plan(pointer, name, sweep.key, sweep.about)
            sweep.plan = list(sweep.asks)
        if sweep.asks and sweep.asked < self.limits.shop_asks and (doubt or sweep.listed is None or sweep.hits > self.limits.view_cap * room) and (self.sweep_room(sweep) >= 2):
            self.sx_sweep_ask(sweep)
            return True
        return self.sx_view_next_row(seen, sweep, name, ids, pointer, shop, room)

    def doubted_ask(self, name, sweep):

        if 0:

            pass
        holds = lambda forms: any((self.note_holds(i, name, forms) for i in sweep.passed))
        last = max((place for _, place, forms in sweep.plan if holds(forms)), default=-1)
        doubt = next((entry for entry in sweep.asks if (entry[0] <= 2 or entry[1] < last) and (not holds(entry[2]))), None)
        return doubt

    def sx_view_next_row(self, seen, sweep, name, ids, pointer, shop, room):
        bare = next((i for i in seen if i not in sweep.probed and self.sx_shop_note(i, name) and (not _sxfact_block(self.viewed(i) or {}))), None)
        if bare:
            sweep.probed.add(bare)
            if self.facts_view(bare, sweep.hold):
                return True
        pool = [i for i in (sweep.listed if sweep.listed is not None else self.row_rank(ids, pointer)) if not self.viewed(i) and i not in shop.tried]
        if not pool and sweep.query and sweep.asks and (sweep.asked < self.limits.shop_asks) and (sweep.views < self.limits.view_cap) and (not self.shop_ranked):
            shop.live -= _note_words(sweep.query.pop())
            sweep.listed, sweep.hits = (None, 0)
            return True
        if not pool or sweep.views >= self.limits.view_cap:
            return False
        sweep.views += 1
        shop.tried.update(pool[:room])
        return bool(self.view_batch(pool[:room], sweep.hold))

    def sx_sweep_ask(self, sweep: _Sweep) -> None:
        name, shop = (sweep.name, sweep.shop)
        sweep.asked += 1
        rank, place, forms = sweep.asks.pop(0)
        word, forms = (forms[0], list(forms[1:]))
        words = [word] + [more[0] for _, _, more in sweep.asks[:FOLLOW_WORDS - 1]] if self.shop_ranked else sweep.query + [word]
        count, found, mine = self.ask_rows(name, words, sweep)
        sized = isinstance(shop.total, int)
        again = [(rank, place, forms)] if forms else []
        self.union_store(sweep, sized, count, shop, found, name)
        if not mine:
            sweep.asks = again + sweep.asks
        elif not self.shop_ranked and (len(mine) < len(found) or (sized and count > shop.total)):
            self.shop_ranked = True
            sweep.asks = [(rank, place, [word])] + sweep.asks
            sweep.asked -= 1
        elif self.shop_ranked:
            sweep.listed, sweep.hits, sweep.asked = (mine, len(mine), self.limits.shop_asks)
        elif sized and count >= shop.total:
            sweep.asks = again + sweep.asks
        else:
            sweep.query.append(word)
            shop.live |= _note_words(word)
            sweep.listed, sweep.hits = (mine, count)

    def ask_rows(self, name, words, sweep):
        seen, _ = self.shop_search(' '.join([name] + words))
        found = [i for i, _ in self.gather_records(seen)] if seen is not None else []
        own = set(self.shop_ids(sweep.key, name))
        mine = [i for i in found if i in own]
        plan = self.value_template()
        page = self.paging(plan[0], seen) if plan and seen is not None else None
        count = page[0] if page and isinstance(page[0], int) else len(found)
        return (count, found, mine)

    def union_store(self, sweep, sized, count, shop, found, name):
        if sweep.whole is not True and sweep.whole != 'first' and sized and (count > shop.total) and (len(found) >= 3) and (found == sorted(found)) and self.sx_walk_start(sweep, 'union'):
            sweep.whole = 'first'
            self.trace.append({'kind': 'sweep_first', 'shop': name, 'why': 'union', 'count': count, 'total': shop.total})

    def followed(self, need: str, with_open: bool=False) -> list[str]:

        if 0:

            pass
        walk = self.walks.get(need)
        return walk.ids + (walk.open if with_open else []) if walk else []

    def walked_names(self, walk: _Walk) -> set[str]:

        if 0:

            pass
        return {s.lower() for s in walk.shops} | {v.lower() for ident in walk.ids for _, v in self.name_fields(ident)}

    @_soft(None)
    def follow_chains(self, pending: list[str], stop: float | None=None) -> None:
        for need in pending:
            if need in self.link_gone:
                continue
            about = need.split(':', 1)[0] if ':' in need else ''
            walk = self.walks.setdefault(need, _Walk(need))
            room = min(self.limits.follow_steps - self.follow_spent, self.left() - self.tail() - self.chain_keep())
            if not walk.ids and walk.end in ('', 'steps') and (room < self.limits.follow_min):
                walk.end = 'steps'
                continue
            while walk.end in ('', 'steps') and len(walk.ids) < self.limits.follow_hops and (not self.finished):
                if self.walk_budget(0) < 2 or (stop is not None and self.clock() > stop) or self.rushed():
                    walk.end = 'steps'
                    break
                walk.end = ''
                skip = self.walked_names(walk)
                self.walk_links = len(walk.ids)
                got = self.sx_shop_sweep(walk.pointer, skip, about)
                self.walk_links = -1
                if got is None:
                    walk.end = 'lost' if self.walk_budget(0) >= 2 else 'steps'
                    break
                settled = len(got['best']) == 1 and (got['passed'] or got['all'])
                got, settled = self.score_link(settled, got, walk, need)
                if not settled and (not got['all']) and (self.walk_budget(0) < 2):
                    walk.end = 'steps'
                    break
                walk.shops.append(got['shop'])
                if not settled:
                    walk.open = got['best'] if len(got['best']) > 1 else got['noted']
                    walk.end = 'tie' if len(got['best']) > 1 else 'none' if got['all'] else 'unread'
                    break
                onward, page = self.take_link(got, walk, skip, about)
                if not onward:
                    onward = self.same_link(walk, page, got['shop'], got['key'], about)
                if not onward:
                    walk.end = walk.end or 'done'
                    break
                walk.pointer = onward
            self.trace.append({'kind': 'follow', 'need': need[:80], 'ids': list(walk.ids), 'end': walk.end, 'open': walk.open[:4], 'spent': self.follow_spent})

    def score_link(self, settled, got, walk, need):
        if not (settled and self.note_sure(got['best'][0], walk.pointer, got['shop'])):
            if got.get('picked'):
                chosen = got['picked']
            elif got.get('judged') is not None and got['judged'] == self.pick_rows(got['shop'], got['key']):
                chosen = ''
            else:
                chosen = self.sx_link_pick(walk.pointer, got['shop'], got['key'], need)
            if chosen:
                got = {**got, 'best': [chosen], 'passed': True}
                settled = True
            elif chosen == '':
                settled = False
                if got['all']:
                    self.link_gone.add(need)
                    self.trace.append({'kind': 'link_gone', 'need': need[:80], 'shop': got['shop']})
        return (got, settled)

    def take_link(self, got, walk, skip, about):
        page = got['best'][0]
        walk.ids.append(page)
        if not self.page_read(page):
            self.page_view(page)
        else:
            self.trace.append({'kind': 'compare_read', 'id': page})
        walk.sure.append(bool(got['sure']))
        walk.said.append(walk.pointer)
        onward = self.next_pointer(self.sx_shop_note(page, got['shop']), skip | {got['shop'].lower()} | {v.lower() for _, v in self.name_fields(page)}, about)
        return (onward, page)

    @_soft(False)
    def follow_adopt(self, need: str, ids: list[str]) -> bool:
        walk = self.walks.get(need)
        if not walk or walk.end not in ('tie', 'none', 'unread', 'lost') or len(ids) <= len(walk.ids) or (ids[:len(walk.ids)] != walk.ids):
            return False
        ident = ids[len(walk.ids)]
        note = self.sx_shop_note(ident) if ident and self.viewed(ident) else ''
        shop = next((v for _, v in self.name_fields(ident) if _mentions(note, v)), '') if note else ''
        if not shop:
            return False
        return self.sx_adopt_link(walk, shop, ident, note, need)

    def sx_adopt_link(self, walk, shop, ident, note, need):
        walk.shops = walk.shops[:len(walk.ids)] + [shop]
        walk.ids.append(ident)
        self.page_view(ident)
        walk.sure.append(False)
        walk.said.append(walk.pointer)
        onward = self.next_pointer(note, self.walked_names(walk), need.split(':', 1)[0])
        walk.pointer, walk.end, walk.open = (onward or walk.pointer, '' if onward else 'done', [])
        self.trace.append({'kind': 'follow_adopt', 'need': need[:80], 'link': ident, 'end': walk.end})
        return True

    @_soft(None)
    def sx_follow_check(self, need: str, ids: list[str]) -> tuple[str, str] | None:
        walk = self.walks.get(need)
        about = need.split(':', 1)[0] if ':' in need else ''
        for ident in ids if walk and walk.ids else []:
            if not ident or ident in walk.ids:
                continue
            for page, shop, sure, said in zip(walk.ids, walk.shops, walk.sure, walk.said):
                if sure and any((v.lower() == shop.lower() for _, v in self.name_fields(ident))) and (not self.note_fit(ident, said, shop, [i for i in self.shop_ids(self.shop_key or '', shop) if self.viewed(i)], about)):
                    return (ident, page)
        return None

    @_soft(list)
    def follow_notes(self, pending: list[str]) -> list[str]:
        lines = []
        for need in pending:
            walk = self.walks.get(need)
            if not walk or not (walk.ids or walk.open):
                continue
            line = self.sx_chain_line(walk, need)
            lines.append(line)
        return lines

    def sx_chain_line(self, walk, need):
        path = ' -> '.join((f'{i} ({s})' for i, s in zip(walk.ids, walk.shops)))
        line = f'{need[:160]}: ' + (f'pages opened in chain order: {path}; each is the listing of its shop whose own note restates the description that points at it (other listings of those shops are not links).' if path else 'no page settled yet.')
        if walk.end == 'done':
            line += f' The note of {walk.ids[-1]} names no further listing, so the chain ends there.'
        elif walk.end == 'tie':
            line += f" Next, {walk.shops[-1]} has several listings whose note fits ({', '.join(walk.open[:4])}, all opened): the description decides between them."
        elif walk.end in ('none', 'unread'):
            line += f' Next shop {walk.shops[-1]}: no opened listing of it carries a note that fits' + (f" (with a note: {', '.join(walk.open[:4])})" if walk.open else '') + '.'
        elif walk.end in ('lost', 'steps'):
            line += ' The code could not follow further' + (' (no steps to spare)' if walk.end == 'steps' else '') + f'; next description: {walk.pointer[:200]}'
        return line

    @_soft('')
    def link_fix(self, need: str, links: list[dict[str, Any]], ids: list[str]) -> str:
        about = need.split(':', 1)[0] if ':' in need else ''
        skip: set[str] = set()
        pointer = need
        at = turns = 0
        while at < len(ids) and turns < 2 * self.limits.follow_hops:
            turns += 1
            ident = ids[at]
            if not ident or not self.viewed(ident):
                break
            own = {v.lower() for _, v in self.name_fields(ident)}
            later = str(links[at + 1].get('about') or '') if at + 1 < len(links) else ''
            shop = self.sx_shop_named(pointer, skip) if pointer else None
            key, name = shop or ('', '')
            mark = f'{name.lower()}|{ident}'
            seen = [i for i in self.shop_ids(key, name) if self.viewed(i)] if shop else []
            if shop and name.lower() not in own:
                onward, past = self.onward_to_own(skip, name, about, seen, own)
                if onward:
                    skip, pointer = (past, onward)
                    continue
            elif shop and self.sx_shop_note(ident, name):
                passed = [i for i in seen if self.note_fit(i, pointer, name, seen, about)]
                if len(passed) == 1 and ident not in passed and (mark not in self.fix_tried):
                    self.fix_tried.add(mark)
                    self.trace.append({'kind': 'link_fix', 'named': ident, 'shop': name, 'noted': True, 'best': passed, 'steps': 0})
                    return f"Code check: of {name}'s opened listings {passed[0]} is the one whose own note restates the description ({pointer[:160]}); the note of {ident} states other values. {passed[0]} is that link, and the chain goes on from its page."
                skip |= own | {name.lower()}
                pointer, at = (self.next_pointer(self.sx_shop_note(ident, name), skip, about) or later, at + 1)
                continue
            got = None
            if shop:
                if name.lower() in own and self.walk_budget(0, self.limits.fix_keep) >= 1 and self.page_view(ident, self.tail() + self.limits.fix_keep):
                    continue
                got = self.fix_sweep(mark, pointer, skip, about, ident, name, got)
            if not got or not got['best'] or ident in got['best']:
                note = self.sx_shop_note(ident)
                skip |= own | ({name.lower()} if shop else set())
                pointer, at = ((self.next_pointer(note, skip, about) if note else '') or later, at + 1)
                continue
            why = f'{ident} is no listing of {name}' if name.lower() not in own else f'{ident} carries no note of {name}'
            if len(got['best']) == 1 and (got['passed'] or got['all']):
                self.page_view(got['best'][0], self.tail() + 1)
                return f"Code check: {why}, so it is not the listing meant; of {name}'s listings {got['best'][0]} is the one whose own note restates the description ({pointer[:160]}): {got['best'][0]} is that link, and the chain goes on from its page."
            return f"Code check: {why}; {name}'s listings whose own note may fit the description ({pointer[:160]}): {', '.join(got['best'][:4] or got['noted'][:4])} (opened). One of these is that link."
        return ''

    def onward_to_own(self, skip, name, about, seen, own):
        past = skip | {name.lower()}
        texts = [self.next_pointer(self.sx_shop_note(other, name), past, about) for other in seen]
        onward = next((text for text in texts if text and (self.sx_shop_named(text, past) or ('', ''))[1].lower() in own), '')
        return (onward, past)

    def fix_sweep(self, mark, pointer, skip, about, ident, name, got):
        if mark not in self.fix_tried and self.walk_budget(0, self.limits.fix_keep) >= 3:
            self.fix_tried.add(mark)
            got = self.sx_shop_sweep(pointer, skip, about, self.limits.fix_keep, True)
            self.trace.append({'kind': 'link_fix', 'named': ident, 'shop': name, 'noted': False, 'best': (got or {}).get('best', [])[:3], 'passed': bool((got or {}).get('passed')), 'all': bool((got or {}).get('all')), 'steps': (got or {}).get('steps', 0)})
        return got

class CartGate:

    def _state(self) -> None:
        self._boot_cartgate = 0
        self.gate_msgs = 0
        self.total_told: tuple[str, float] | None = None
        self.gate_ok: set[tuple[str, str]] = set()
        self.done_log: list[str] = []
        self.done_steps: list[int] = []
        self.note_sold = False
        self.sold_holds = 0
        self.line_holds = 0
        self.fit_holds = 0

    def cart_mark(self) -> str:

        if 0:

            pass
        return _dump(sorted(self.cart_lines.items()))

    def gate_due(self, stage: str) -> bool:

        if 0:

            pass
        return any((p['when'] == stage for p in self.process)) and (stage, self.cart_mark() + f'#{self.version}') not in self.gate_ok

    def approval_due(self) -> bool:

        if 0:

            pass
        return any((p['when'] == 'order' and p['messages'] > 0 for p in self.process))

    def forbidden_approvals(self) -> list[str]:

        if 0:

            pass
        return [] if self.approval_due() else [f['step'] for f in self.forbidden if f['approval']]

    def forbids_message(self, text: str) -> str:

        if 0:

            pass
        steps = self.forbidden_approvals()
        low = ' '.join(str(text or '').lower().split())
        if not steps or not re.search(APPROVAL_ASK, low) or (not re.search(APPROVAL_OF, low)):
            return ''
        return steps[0]

    def total_steps(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:

        if 0:

            pass
        return [p for p in steps if p['messages'] > 0 and (not p.get('reply', True)) and re.search(TOTAL_STEP, p['step'], re.I)]

    def cart_total(self) -> float | None:
        self.know_prices()
        lines = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        prices = [self.price_of(i) for i in lines]
        if not lines or any((price is None for price in prices)):
            return None
        return float(sum(((p or 0.0) * (self.sx_held_units(i) or 0) for i, p in zip(lines, prices))))

    def total_done(self, steps: list[dict[str, Any]]) -> bool:

        if 0:

            pass
        total = self.cart_total()
        return bool(steps) and len(self.total_steps(steps)) == len(steps) and (total is not None) and (self.total_told == (self.cart_mark(), total))

    @_soft('')
    def sx_tell_total(self, steps: list[dict[str, Any]]) -> str:
        if not self.total_steps(steps) or not self.roles.get('ask') or self.msg_used >= self.msg_limit or (self.left() < self.limits.gate_steps):
            return ''
        total = self.cart_total()
        if total is None or self.total_told == (self.cart_mark(), total):
            return ''
        amount = str(int(total)) if float(total).is_integer() else f'{total:.2f}'
        unit = ' '.join(str(self.brief.get('budget_unit') or '').split())
        text = f'The order total is {amount}' + (f' {unit}' if unit else '') + '.'
        if self.forbids_message(text):
            return ''
        again = self.total_told is not None
        batch = self.send([(1, '', text)], 1)
        if not batch:
            return ''
        self.gate_msgs += 1
        self.total_told = (self.cart_mark(), total)
        self.trace.append({'kind': 'total_told', 'total': total, 'again': again, 'left': self.left()})
        return f'Q: {text}\nA: {batch[0][2]}'

    @_part
    def gate(self, stage: str) -> tuple[bool, str]:
        steps = [p for p in self.process if p['when'] == stage]
        if not steps or self.finished or (not self.gate_due(stage)):
            return (True, '')
        ending = {self.roles.get('buy'), self.roles.get('refuse')} - {None}
        tools = [f"- {t['function']['name']}: {t['function'].get('description', '')} | parameters: {_dump(t['function'].get('parameters') or {})}" for t in self.tools if t['function']['name'] not in ending]
        said: list[str] = []
        nudged = False
        line = self.sx_tell_total(steps) if stage == 'order' else ''
        if line:
            said.append(line)
        for _ in range(self.limits.gate_rounds):
            prompt = self.sx_gate_prompt(stage, steps, tools)
            got = self.ask('gate', prompt, [HEAVY, LIGHT] if nudged else [LIGHT, HEAVY])
            if got is None:
                break
            told: list[str] = []
            hold = ''
            had = [len(item.told) for item in self.items]
            if said:
                self.sx_take_heard({'needs': got.get('needs')}, told)
                hold = str(got.get('hold') or '').strip()
            call = got.get('call') if isinstance(got.get('call'), dict) else None
            if call and stage == 'order' and self.total_done(steps):
                self.trace.append({'kind': 'total_call_dropped', 'tool': str(call.get('tool') or '')[:40]})
                call = None
            self.trace.append({'kind': 'gate', 'stage': stage, 'call': _clip(call, 200), 'steps': _clip(got.get('steps'), 120), 'hold': hold[:200], 'told': told})
            if told or hold:
                self.version += 1
                searched = self.late_value_search(had) if told and stage == 'order' else ''
                return (False, ('Before going on, Aura did the steps the request asks for:\n' + '\n'.join(said) + '\n' if said else '') + ("The shopper's reply changes the task: " + '; '.join(told + ([hold] if hold else [])) + '. Fix the cart for it, then check out again.') + ('\n' + searched if searched else ''))
            name = str((call or {}).get('tool') or '')
            unproven = self.sx_unproven_steps(got, stage, steps)
            if not call and unproven and (not said) and (not nudged) and self.roles.get('ask') and (self.msg_used < self.msg_limit) and (self.left() >= self.limits.gate_steps):
                nudged = True
                self.trace.append({'kind': 'gate_unproven', 'steps': _clip(unproven, 120)})
                self.done_log.append(f'(Aura: no line made since the cart last changed at step {self.cart_at} shows ' + '; '.join((str(e.get('step') or '') for e in unproven))[:200] + f' done, and {self.msg_limit - self.msg_used} message(s) and {self.left()} steps are left: give the call that does it)')
                self.done_steps.append(-1)
                continue
            if not call or name not in self.schemas or name in ending:
                if not call:
                    self.gate_ok.add((stage, self.cart_mark() + f'#{self.version}'))
                break
            if self.left() < self.limits.gate_steps or (name == self.roles.get('ask') and self.msg_used >= self.msg_limit):
                break
            faults: list[str] = []
            args = _shape(call.get('args') if isinstance(call.get('args'), dict) else {}, self.schemas[name], 'args', faults)
            if faults:
                break
            if name == self.roles.get('ask'):
                text = max(_strings(args), key=len, default='')
                if not text:
                    break
                barred = self.forbids_message(text)
                if barred:
                    self.trace.append({'kind': 'forbidden_message', 'where': 'gate', 'step': barred, 'text': text[:200]})
                    self.done_log.append(f'(Aura did not send it: the request says not to: {barred})')
                    self.done_steps.append(-1)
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
            self.ingest_observation(seen)
            self.done_log.append(f'step {self.step}: {name} {_dump(args)} -> {self.show(seen)[:300]} (cart then: {self.cart_mark()})')
            self.done_steps.append(self.step)
            said.append(f'{name} {_dump(args)} -> {self.show(seen)[:400]}')
        return (True, 'Before going on, Aura did the steps the request asks for:\n' + '\n'.join(said) if said else '')

    def sx_gate_prompt(self, stage, steps, tools):
        prompt = GATE.replace('STAGE', 'place the order' if stage == 'order' else 'end without a purchase') + '\n\nREQUEST:\n' + self.request + '\n\nSTEPS DUE NOW:\n' + '\n'.join((f"- {p['step']}" for p in steps)) + ('\n\nSTEPS THE REQUEST FORBIDS (never give a call that does one):\n' + '\n'.join((f"- {f['step']}" for f in self.forbidden)) if self.forbidden else '') + '\n\nLEDGER:\n' + self.sx_ledger() + '\n\nCART NOW: ' + self.cart_text() + '\n\nRECORD (messages and step calls so far):\n' + ('\n'.join((f'{i}. {line}' for i, line in enumerate(self.done_log, 1))) or '(nothing yet)') + ('\n\nSTORE NOTES SEEN:\n' + '\n'.join(self.notes[-4:]) if self.notes else '') + f"\n\nMESSAGES LEFT: {max(0, self.msg_limit - self.msg_used)}   STEPS LEFT: {self.left()} (the {('order' if stage == 'order' else 'ending')} itself takes one)" + '\n\nTOOLS:\n' + '\n'.join(tools)
        return prompt

    def sx_unproven_steps(self, got, stage, steps):
        shown = [e for e in _items(got.get('steps')) if isinstance(e, dict)]
        talk = stage == 'order' and any((p['messages'] > 0 for p in steps))
        lines = range(1, len(self.done_log) + 1)
        proof = {i for i in lines if not talk or (i <= len(self.done_steps) and self.done_steps[i - 1] > self.cart_at)}
        unproven = [e for e in shown if e.get('done') is not True or not any(((_count(n) or 0) in proof for n in _items(e.get('lines'))))]
        return unproven

    def approved_note(self) -> str:

        if 0:

            pass
        if not any((p['when'] == 'order' and p['messages'] > 0 for p in self.process)):
            return ''
        if not any((stage == 'order' for stage, _ in self.gate_ok)):
            return ''
        if self.msg_limit - self.msg_used > 0:
            return 'The shopper approved the basket as it stood. If you change it, Aura asks for the approval again before the next checkout (a message is kept for that).'
        return 'The shopper approved the basket as it stood, and no message is left to ask again: a changed basket would be ordered unapproved. Check out this same basket again unless the refusal makes one of its lines unbuyable (sold out), puts the total over the budget now in force, or leaves a cheaper fitting listing under a cheapest-first rule.'

class CartLines:

    def _state(self) -> None:
        self._boot_cartlines = 0
        self.cart_touched = False
        self.cart_at = -1
        self.cart_seen_at = -1
        self.cart_view: Any = None
        self.cart_lines: dict[str, int] = {}
        self.id_args: set[tuple[str, str]] = set()
        self.cart_said = ''

    def cart_text(self) -> str:

        if 0:

            pass
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            return _dump(_clip(self.cart_view, 300))[:3000]
        return "lines by Aura's record of the cart calls (listing: units): " + _dump(self.cart_lines)

    @_soft('')
    def sx_cart_account(self) -> str:
        ids = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        if not ids:
            return ''
        memo = dict(self.owners_seen)
        try:
            owners = self.line_owners(ids)
        finally:
            self.owners_seen = memo
        many = len(self.items) > 1
        lines = []
        total = 0.0
        priced = True
        for ident in ids:
            units = self.sx_held_units(ident)
            mine = owners[ident]
            text = (f'item {mine[0]}: ' if many and len(mine) == 1 else '') + f'{ident} x{units}'
            if len(mine) == 1 and sum((1 for other in ids if owners[other] == mine)) == 1 and (units != self.items[mine[0] - 1].qty):
                text += f' (asked: x{self.items[mine[0] - 1].qty})'
            priced, text, total = self.priced_text(ident, total, units, text, priced)
            lines.append(text)
        text = "[cart now, by Aura's count] " + '; '.join(lines)
        if priced and len(lines) > 1 and (self.brief.get('budget_scope') != 'each'):
            text += f' | total {total:.10g}'
        held = {mine[0] for mine in owners.values() if len(mine) == 1}
        missing = [n for n in range(1, len(self.items) + 1) if n not in held]
        if many and missing and all((len(mine) == 1 for mine in owners.values())):
            text += ' | no line yet: ' + ', '.join((f'item {n}' for n in missing))
        return text

    def line_owners(self, ids):
        cat_key = self.sx_category_key()
        owners = {i: [n for n, item in enumerate(self.items, 1) if cat_key and self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))] for i in ids}
        return owners

    def priced_text(self, ident, total, units, text, priced):

        if 0:

            pass
        price = self.price_of(ident)
        if price is None:
            priced = False
        else:
            total += price * units
            text += f' at {price:.10g}' + (f' = {price * units:.10g}' if units != 1 else '')
        if self.sold_out(ident):
            text += ', sold out'
        return (priced, text, total)

    def sx_held_units(self, ident: str) -> int:
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            stack: list[Any] = [self.cart_view]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    if ident in [v.strip() for v in node.values() if isinstance(v, str)]:
                        counts = self.unit_counts(node)
                        if len(counts) == 1:
                            return counts[0]
                    stack += [v for v in node.values() if isinstance(v, (dict, list))]
                elif isinstance(node, list):
                    stack += node
        return self.cart_lines.get(ident, 1)

    def unit_counts(self, node):

        if 0:

            pass
        qty_money = '\\b(?:price|prices|cost|costs|fee|fees|cents?|money|paid|due|subtotal|charge|charges|spend|spent)\\b'
        qty_named = '\\b(?:qty|quantity)\\b'
        counts = [_count(v) for k, v in node.items() if not isinstance(v, str) and _count(v) is not None and re.search('\\b(?:qty|quantity|count|units?)\\b', _words(k)) and (re.search(qty_named, _words(k)) or not re.search(qty_money, _words(k)))]
        return counts

    def cart_ids(self) -> list[str]:

        if 0:

            pass
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            text = _dump(self.cart_view)
            return [i for i in self.rows if i in text]
        return list(self.cart_lines)

    def cheaper_review(self, cart: list[str]) -> list[str]:
        if self.brief.get('pick') != 'cheapest':
            return []
        out: list[str] = []
        for line in cart:
            number = self.item_number(line)
            price = self.price_of(line)
            if not number or price is None:
                continue
            pool = self.cheaper_fits(number, cart, out, price, line)
            out += sorted(pool, key=lambda i: self.price_of(i) or 0.0)[:self.limits.cheaper_review]
        return out

    def cheaper_fits(self, number, cart, out, price, line):
        pool = [i for i in self.named_ids(number) if i in self.full and i not in cart and (i not in out) and self.buyable(i) and (self.price_of(i) is not None) and ((self.price_of(i) or 0.0) < price - 1e-09)]
        pool = [i for i in pool if self.unstated_need(i, number) is None and self.phrase_fit(i, number) is not False]
        if self.bound:
            pool = [i for i in pool if not self.fit_faults([c for c in cart if c != line] + [i])]
        return pool

    def sx_others(self, skip: list[str], limit: int=30, first: list[str] | None=None) -> str:
        lines = []
        head, order = self.showing_order(first)
        for ident in head + [i for i in order if i not in head]:
            if ident in skip or self.sold_out(ident):
                continue
            sx_record = self.full.get(ident) or self.rows.get(ident)
            lines.append(_dump(_clip(sx_record, 160))[:900])
            if len(lines) >= limit:
                break
        return '\n'.join(lines)

    def showing_order(self, first):

        if 0:

            pass
        order = list(reversed(self.seen_order))
        if self.brief.get('pick') == 'cheapest':
            order.sort(key=lambda i: (i not in self.full, self.price_rank(i)))
        head = list(first or [])
        return (head, order)

    @_part
    def set_cart(self, lines: dict[str, int], keep: int) -> bool:
        cart = self.roles.get('cart') or ''
        calls = self.sx_cart_calls(lines, []) if cart else None
        if not calls or len(calls) + keep > self.left():
            return False
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            reply = None if faults else self.act(cart, args)
            if reply is None:
                return False
            self.sx_note_cart(cart, args, reply.get('observation'))
            if self.finished:
                return False
        return True

    def count_fixes(self) -> list[tuple[str, int, int]]:
        cat_key = self.sx_category_key()
        if not cat_key:
            return []
        out = []
        for ident in self.cart_ids():
            have = self.sx_held_units(ident) or 0
            mine, owners = self.sx_sole_owner_lines(ident, cat_key)
            if have > 0 and len(owners) == 1 and (len(mine) == 1) and (have != self.items[owners[0] - 1].qty) and (not self.sold_out(ident)):
                out.append((ident, have, self.items[owners[0] - 1].qty))
        return out

    def sx_sole_owner_lines(self, ident, cat_key):
        owners = [n for n, item in enumerate(self.items, 1) if self.owns(item, str((self.rows.get(ident) or {}).get(cat_key) or ''))]
        mine = [i for i in self.cart_ids() if (self.cart_lines.get(i, 1) or 0) > 0 and len(owners) == 1 and self.owns(self.items[owners[0] - 1], str((self.rows.get(i) or {}).get(cat_key) or ''))]
        return (mine, owners)

    @_part
    def sx_fix_counts(self, wrong: list[tuple[str, int, int]]) -> list[str]:
        name = self.roles.get('cart') or ''
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        count, mode, target = self.sx_count_keys(props, name, schema)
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
        if len(calls) + self.limits.fix_calls_keep > self.left():
            return []
        return self.run_count_calls(calls, schema, name)

    def sx_count_keys(self, props, name, schema):
        texts = _free_texts(props)
        target = next((k for t, k in sorted(self.id_args) if t == name and k in texts), None) or next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        count = next((k for k, v in props.items() if isinstance(v, dict) and 'integer' in _kinds(v)), None)
        mode = next((k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and (len(v['enum']) >= 2)), None)
        return (count, mode, target)

    def run_count_calls(self, calls, schema, name):
        done = []
        for args in calls:
            faults: list[str] = []
            args = _shape(args, schema, 'args', faults)
            if faults:
                break
            reply = self.act(name, args)
            if reply is None or self.finished:
                break
            self.sx_note_cart(name, args, reply.get('observation'))
            self.cart_said = _dump(reply.get('observation'))
            self.observe(name, reply.get('observation'))
            done.append(_dump(args) + ' -> ' + self.show(reply.get('observation'))[:300])
        self.trace.append({'kind': 'count_fix', 'calls': done})
        return done

    def sx_cart_calls(self, lines: dict[str, int], drop: list[str]) -> list[dict[str, Any]] | None:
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
        count, mode, target = self.sx_line_keys(props, name, schema)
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
        return self.adding_calls(lines, name, calls, target, mode, props, count)

    def sx_line_keys(self, props, name, schema):
        texts = [k for k, s in props.items() if isinstance(s, dict) and 'string' in _kinds(s) and ('enum' not in s)]
        target = next((k for t, k in sorted(self.id_args) if t == name and k in texts), None) or next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        count = next((k for k, s in props.items() if isinstance(s, dict) and 'integer' in _kinds(s)), None)
        mode = next((k for k, s in props.items() if isinstance(s, dict) and isinstance(s.get('enum'), list) and (len(s['enum']) >= 2)), None)
        return (count, mode, target)

    def adding_calls(self, lines, name, calls, target, mode, props, count):

        if 0:

            pass
        for ident, want in lines.items():
            have = self.cart_lines.get(ident, 0) if ident in self.cart_ids() else 0
            if have == want:
                continue
            if have and (not self.cart_sets(name)):
                return None
            calls.append({target: ident, **({mode: props[mode]['enum'][0]} if mode else {}), **({count: want} if count else {})})
        return calls

    def sx_resolve_ids(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str]:
        if name not in {self.roles.get(r) for r in ('cart', 'open', 'offer', 'compare')} - {None} or not self.id_key:
            return (args, '')
        free = self.free_id_keys(name)
        if len(free) != 1 or (name != self.roles.get('cart') and (name, free[0]) not in self.id_args):
            return (args, '')

        def sx_fix(value: Any) -> tuple[Any, str]:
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
        return self.mend_values(args, free, sx_fix)

    def free_id_keys(self, name):

        if 0:

            pass
        props = (self.schemas.get(name) or {}).get('properties') or {}
        free = [k for k, v in props.items() if isinstance(v, dict) and ('string' in _kinds(v) or 'array' in _kinds(v)) and ('enum' not in v)]
        return free

    def mend_values(self, args, free, sx_fix):
        out = dict(args)
        for key in free:
            if key not in args:
                continue
            fixed = [sx_fix(v) for v in args[key]] if isinstance(args[key], list) else [sx_fix(args[key])]
            problem = next((p for _, p in fixed if p), '')
            if problem:
                return (args, problem)
            out[key] = [v for v, _ in fixed] if isinstance(args[key], list) else fixed[0][0]
        return (out, '')

    def cart_sets(self, name: str) -> bool:

        if 0:

            pass
        props = self.schemas.get(name, {}).get('properties') or {}
        if any((isinstance(s, dict) and isinstance(s.get('enum'), list) and (len(s['enum']) >= 2) for s in props.values())):
            return False
        return any((isinstance(s, dict) and 'integer' in _kinds(s) and (s.get('minimum') == 0) for s in props.values()))

    def sx_whole_removal(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = self.schemas.get(name, {}).get('properties') or {}
        count = next((k for k, v in spec.items() if isinstance(v, dict) and 'integer' in _kinds(v)), None)
        removal = any((isinstance((spec.get(k) or {}).get('enum'), list) and v in spec[k]['enum'][1:] for k, v in args.items()))
        ident = next((v for v in args.values() if isinstance(v, str) and v in self.cart_lines), None)
        return {**args, count: min(self.cart_lines[ident], spec[count].get('maximum', self.cart_lines[ident]))} if count and removal and ident and (count not in args) else args

    def sx_note_cart(self, name: str, args: dict[str, Any], seen: Any=None) -> None:
        if _cart_refused(seen):
            self.trace.append({'kind': 'cart_refused', 'tool': name, 'reply': _clip(seen, 200)})
            return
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
        if whole:
            self.cart_lines = {i: c for i, c in lines if c and c > 0}
            return
        sets = self.cart_sets(name)
        for ident, count in lines:
            self.sx_count_line(ident, removal, spec, count, sets)

    def sx_count_line(self, ident, removal, spec, count, sets):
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

class CartFit:

    def _state(self) -> None:
        self._boot_cartfit = 0
        self.fit_cached: tuple[Any, dict[str, Any]] | None = None
        self.fit_leads: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())
        self.fit_asked: set[tuple[int, int]] = set()
        self.bound: list[tuple[int, int]] = []

    def fit_index(self) -> dict[str, Any]:

        if 0:

            pass
        state = (len(self.seen_order), len(self.full), sum((len(v) for v in self.views.values())), self.fit_leads)
        if self.fit_cached and self.fit_cached[0] == state:
            return self.fit_cached[1]
        marks, notes = self.read_fit_marks()
        self.fit_cached = (state, {'marks': marks, 'notes': notes})
        return self.fit_cached[1]

    def read_fit_marks(self):
        marks: dict[str, dict[str, Any]] = {}
        notes: dict[str, set[str]] = {}
        for ident in self.seen_order:
            marks[ident] = _sxfit_marks(self.fit_text(ident), self.fit_leads)
            for part, codes in marks[ident]['also']:
                notes.setdefault(part, set()).update(codes)
        return (marks, notes)

    def fit_text(self, ident: str) -> str:
        sx_record = self.full.get(ident) or self.rows.get(ident) or {}
        text = ' '.join((str(v) for v in sx_record.values() if isinstance(v, str)))
        return text + ' ' + '. '.join((f'{k} {v}' for block in sx_record.values() if isinstance(block, dict) for k, v in block.items() if isinstance(v, str)))

    @_soft(None)
    @_part
    def sx_learn_fit_words(self) -> None:
        for part, main in self.bound:
            if (part, main) in self.fit_asked or self.finished:
                continue
            devices, parts = (self.item_ids(main), self.item_ids(part))
            if len(devices) < LINK_ROWS or len(parts) < LINK_ROWS:
                continue
            index = self.fit_index()
            marks = index['marks']
            if self.sx_link_system(part, main, index) or (any(((marks.get(i) or {}).get('codes') for i in devices)) and any((self.fit_set(i, index) for i in parts))):
                self.fit_asked.add((part, main))
                continue
            if not self.judges() or self.model_room() <= self.limits.call_floor:
                return
            self.fit_asked.add((part, main))
            prompt, shown = self.sx_fit_words_prompt(devices, parts, main, part)
            got = self.ask('fitwords', prompt) or {}
            kept = self.sx_kept_leads(got, shown)
            if len(kept) == 2:
                self.fit_leads = (self.fit_leads[0] + (kept['device'],), self.fit_leads[1] + (kept['part'],))
            self.trace.append({'kind': 'fit_words', 'pair': [part, main], 'got': {k: str(got.get(k) or '')[:60] for k in ('device', 'part')}, 'kept': kept if len(kept) == 2 else {}})

    def sx_fit_words_prompt(self, devices, parts, main, part):
        pick = lambda ids: sorted(ids, key=lambda i: (i not in self.full, ids.index(i)))[:FIT_SAMPLES]
        shown = {'device': pick(devices), 'part': pick(parts)}
        prompt = FITWORDS + f'\n\nDEVICE RECORDS ({self.items[main - 1].name}):\n' + '\n'.join(('- ' + self.fit_text(i)[:FIT_SAMPLE_CHARS] for i in shown['device']))
        prompt += f'\n\nPART RECORDS ({self.items[part - 1].name}):\n' + '\n'.join(('- ' + self.fit_text(i)[:FIT_SAMPLE_CHARS] for i in shown['part']))
        return (prompt, shown)

    def sx_kept_leads(self, got, shown):
        kept: dict[str, str] = {}
        for kind, tail in (('device', '\\s*[:.]?\\s*' + FIT_CODE + '\\b'), ('part', '\\s*:?\\s+[^.;]*?' + FIT_CODE + '\\b')):
            lead = ' '.join(str(got.get(kind) or '').split()).strip(' :.')
            if not lead or len(lead) > FIT_LEAD_CHARS or (not re.search('[A-Za-z]{2}', lead)):
                continue
            if sum((1 for i in shown[kind] if re.search(_lead_pattern(lead) + tail, self.fit_text(i), re.I))) >= 2:
                kept[kind] = lead
        return kept

    def fit_set(self, ident: str, index: dict[str, Any]) -> set[str]:

        if 0:

            pass
        mark = index['marks'].get(ident) or {}
        found = set(mark.get('works') or [])
        if mark.get('own'):
            found |= index['notes'].get(mark['own'], set())
        return found

    def sx_link_system(self, part: int, main: int, index: dict[str, Any]) -> tuple[int, int, set[str]] | None:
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

        if 0:

            pass
        own = set((index['marks'].get(carried) or {}).get('fam') or []) & families
        named = set((index['marks'].get(namer) or {}).get('named') or []) & families
        return bool(own & named) if own and named else None

    def link_faults(self, part: int, main: int, device: str, lines: list[str], index: dict[str, Any]) -> list[str]:
        system = self.sx_link_system(part, main, index)
        if not system:
            return []
        carrier, _, families = system
        marks = index['marks']
        faults = []
        for line in lines:
            carried, namer = (line, device) if carrier == part else (device, line)
            if self.link_holds(carried, namer, families, index) is not False:
                continue
            self.sx_series_fault(marks, namer, families, carrier, carried, faults, main)
        return faults

    def sx_series_fault(self, marks, namer, families, carrier, carried, faults, main):
        wanted = set(marks[namer].get('named') or []) & families
        good = [i for i in self.item_ids(carrier) if set(marks[i].get('fam') or []) & wanted and (not self.sold_out(i)) and (i != carried)][:4]
        faults.append(f"{carried} is of series {', '.join(sorted(set(marks[carried].get('fam') or []) & families))}, while {namer} takes {', '.join(sorted(wanted))}" + (f"; seen listings of that series: {', '.join(good)}" if good else f"; search that series with the item's words, or take another {self.items[main - 1].name} whose series the wanted lines carry"))

    def series_for(self, number: int, exist: list[str] | tuple[str, ...]=()) -> list[str]:
        index = self.fit_index()
        marks = index['marks']
        counts, held, opened = self.sx_count_series(number, index, marks)
        first = list(dict.fromkeys(held + [f for f in exist if f in counts] + opened))
        return (first + [f for f in sorted(counts, key=lambda f: (-counts[f], f)) if f not in first])[:self.limits.link_searches]

    def sx_count_series(self, number, index, marks):
        counts: dict[str, int] = {}
        held: list[str] = []
        opened: list[str] = []
        cart = self.cart_ids()
        for part, main in self.bound:
            system = self.sx_link_system(part, main, index) if number in (part, main) else None
            if not system:
                continue
            for member in (part, main):
                for i in self.item_ids(member):
                    tags = set((marks.get(i) or {}).get('fam') or []) | set((marks.get(i) or {}).get('named') or [])
                    for family in sorted(tags & system[2]):
                        counts[family] = counts.get(family, 0) + 1
                        if i in cart and family not in held:
                            held.append(family)
                        elif member == main and i in self.full and (family not in opened):
                            opened.append(family)
        return (counts, held, opened)

    def exist_series(self, number: int) -> list[str]:
        mains = {main for part, main in self.bound if number in (part, main)}
        return list(dict.fromkeys((code for main in sorted(mains) for code, _ in self.sx_part_series(main))))

    def fit_faults(self, lines: list[str] | None=None) -> list[str]:
        if not self.bound:
            return []
        self.sx_learn_fit_words()
        index = self.fit_index()
        cart = self.cart_ids() if lines is None else list(lines)
        faults = []
        for part, main in self.bound:
            faults += self.sx_pair_links(part, main, cart, index)[1]
        return faults

    def sx_pair_links(self, part: int, main: int, lines: list[str], index: dict[str, Any]) -> tuple[str, list[str]]:
        devices = [i for i in lines if i in self.item_ids(main)]
        parts = [i for i in lines if i in self.item_ids(part)]
        if len(devices) != 1 or not parts:
            return ('untested', [])
        device = devices[0]
        linked = self.link_faults(part, main, device, parts, index)
        if linked:
            return ('fail', linked)
        system = self.sx_link_system(part, main, index)
        codes = set(index['marks'].get(device, {}).get('codes') or [])
        if system:
            sx_known = all((self.link_holds(*((line, device) if system[0] == part else (device, line)), system[2], index) is not None for line in parts))
        else:
            sx_known = bool(codes) and all((self.fit_set(line, index) for line in parts))
        if not codes:
            return ('ok' if sx_known else 'unknown', [])
        return self.sx_code_faults_of(index, codes, parts, part, lines, device, sx_known)

    def sx_code_faults_of(self, index, codes, parts, part, lines, device, sx_known):
        barred = lambda i: set(index['marks'].get(i, {}).get('bars') or [])
        covers = lambda i: any((_code_hit(p, c) for p in self.fit_set(i, index) for c in codes)) and (not any((_code_hit(p, c) for p in barred(i) for c in codes)))
        faults = []
        for line in parts:
            fits = self.fit_set(line, index)
            if fits and (not covers(line)):
                good = [i for i in self.item_ids(part) if covers(i) and (not self.sold_out(i)) and (i not in lines)][:4]
                faults.append(f"{line} ({self.items[part - 1].name}) works with {', '.join(sorted(fits)[:4])}, not with {device} ({', '.join(sorted(codes))})" + (f"; seen parts of that kind that work with it: {', '.join(good)}" if good else '; no seen part of that kind works with it, so look for one or switch the device: ' + self.sx_fit_plan(short=True)))
        return ('fail', faults) if faults else ('ok' if sx_known else 'unknown', [])

    def link_state(self, lines: list[str]) -> dict[tuple[int, int], str]:
        if not self.bound:
            return {}
        self.sx_learn_fit_words()
        index = self.fit_index()
        return {(part, main): self.sx_pair_links(part, main, list(lines), index)[0] for part, main in self.bound}

    def sx_fit_unread(self, ids: list[str]) -> list[str]:
        self.sx_learn_fit_words()
        index = self.fit_index()
        marks = index['marks']
        unread = []
        for part, main in self.bound:
            devices = [i for i in ids if i in self.item_ids(main)]
            parts = [i for i in ids if i in self.item_ids(part)]
            if not devices or not parts:
                continue
            system = self.sx_link_system(part, main, index)
            for device in devices:
                for line in parts:
                    sx_known = self.pair_readable(system, part, line, device, index, marks)
                    if not sx_known:
                        unread.append(f'{line} ({self.items[part - 1].name}) with {device} ({self.items[main - 1].name})')
        return unread

    def pair_readable(self, system, part, line, device, index, marks):
        if system:
            carried, namer = (line, device) if system[0] == part else (device, line)
            sx_known = self.link_holds(carried, namer, system[2], index) is not None
        else:
            sx_known = bool((marks.get(device) or {}).get('codes')) and bool(self.fit_set(line, index))
        return sx_known

    def faulty_cart(self, lines: list[str], missing: list[str]) -> bool:

        if 0:

            pass
        return self.verdicts.get(self.check_key(lines)) is False or bool(self.fit_faults(lines))

    def sx_fit_plan(self, short: bool=False) -> str:
        if not self.bound:
            return ''
        self.sx_learn_fit_words()
        index = self.fit_index()
        lines = []
        for main in sorted({m for _, m in self.bound}):
            parts = [p for p, m in self.bound if m == main]
            tally = self.sx_code_tally(parts, index, main)
            text = self.sx_tally_text(tally, main, index)
            if text:
                lines.append(f"codes the {self.items[main - 1].name} candidates' parts name -> {text}")
            sets = self.sx_cheapest_sets(main, parts, index) if self.brief.get('pick') == 'cheapest' else ''
            if sets:
                lines.append(sets)
        if not lines:
            return ''
        return ' | '.join(lines) if short else "[fit plan: a device fits a part when the part's text names the device's model code or another name it is sold as, or when the device's text names the series of the part's code; try one search of a code or series with the item's words, and if it finds nothing list the device's category and read the codes on its rows] " + ' | '.join(lines)

    def sx_code_tally(self, parts, index, main):
        tally: dict[str, dict[int, int]] = {}
        for p in parts:
            for i in self.item_ids(p):
                if self.sold_out(i):
                    continue
                for code in sorted(self.fit_set(i, index)):
                    tally.setdefault(code, {}).setdefault(p, 0)
                    tally[code][p] += 1
        for p in parts:
            system = self.sx_link_system(p, main, index)
            for i in self.item_ids(p) if system and system[0] == p else []:
                for code in sorted(set((index['marks'].get(i) or {}).get('fam') or []) & system[2]) if not self.sold_out(i) else ():
                    tally.setdefault(code, {}).setdefault(p, 0)
                    tally[code][p] += 1
        return tally

    def sx_tally_text(self, tally, main, index):
        ranked = sorted(tally.items(), key=lambda kv: (-len(kv[1]), -sum(kv[1].values())))[:6]
        devices = {code: [i for i in self.item_ids(main) if code in ((index['marks'].get(i) or {}).get('named') or []) or any((_code_hit(code, c) for c in index['marks'].get(i, {}).get('codes') or []))][:2] for code, _ in ranked}
        text = '; '.join((f'{code}: ' + ', '.join((f'{n} {self.items[p - 1].name}' for p, n in sorted(per.items()))) + (f" (device seen: {', '.join(devices[code])})" if devices[code] else ' (device not seen yet)') for code, per in ranked))
        return text

    @_soft('')
    def sx_cheapest_sets(self, main: int, parts: list[int], index: dict[str, Any]) -> str:
        options = []
        systems = {part: self.sx_link_system(part, main, index) for part in parts}
        shelves = self.priced_shelves(index, parts)
        for device in self.item_ids(main):
            codes = index['marks'].get(device, {}).get('codes') or []
            price = self.price_of(device)
            if not (codes or index['marks'].get(device, {}).get('named')) or price is None or (not self.buyable(device)):
                continue
            total = price * self.items[main - 1].qty
            picks = [device]
            for part in parts:
                system = systems[part]
                fitting = self.fitting_part(shelves, part, codes, system, device, index)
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

    def priced_shelves(self, index, parts):

        if 0:

            pass
        shelves = {part: sorted(((self.price_of(i), i, self.fit_set(i, index), index['marks'].get(i, {}).get('bars') or []) for i in self.item_ids(part) if self.price_of(i) is not None and self.buyable(i)), key=lambda o: (o[0], o[1])) for part in parts}
        return shelves

    def fitting_part(self, shelves, part, codes, system, device, index):

        if 0:

            pass
        fitting = next((i for _, i, fits, bars in shelves[part] if any((_code_hit(p, c) for p in fits for c in codes)) and (not any((_code_hit(p, c) for p in bars for c in codes))) or (system and system[0] == part and (self.link_holds(i, device, system[2], index) is True))), None)
        return fitting

    def missing_items(self) -> list[int]:
        cat_key = self.sx_category_key()
        ids = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        if not cat_key or len(ids) >= len(self.items):
            return []
        return self.unheld_kinds(cat_key, ids)

    def unheld_kinds(self, cat_key, ids):
        sx_labels = [str(r.get(cat_key) or '') for r in self.rows.values()]
        held = [str((self.rows.get(i) or {}).get(cat_key) or '') for i in ids]
        return [n for n, item in enumerate(self.items, 1) if any((self.owns(item, label) for label in sx_labels)) and (not any((self.owns(item, label) for label in held)))]

    def unheld_items(self) -> list[int]:

        if 0:

            pass
        return self.missing_items() if self.cart_ids() else list(range(1, len(self.items) + 1))

    def names_item(self, number: int, label: str) -> bool:

        if 0:

            pass
        item = self.items[number - 1]
        words = _words(label)
        return bool(words) and (words in {_words(item.shelf or ''), _words(item.name)} - {''} or (bool(_roots(item.name)) and _roots(label) == _roots(item.name)))

    def named_ids(self, number: int) -> list[str]:
        cat_key = self.sx_category_key()
        ids = self.item_ids(number)
        exact = [i for i in ids if cat_key and self.names_item(number, str((self.rows.get(i) or {}).get(cat_key) or ''))]
        return exact or ids

    def clause_fit(self, number: int, taken: Any=()) -> str | None:
        fits = [i for i in self.named_ids(number) if i in self.full and i not in taken and self.buyable(i) and (self.price_of(i) is not None) and self.clause_needs(i, number)]
        return min(fits, key=lambda i: self.price_of(i) or 0.0) if fits else None

    def clause_needs(self, ident: str, number: int) -> bool:
        block = _sxfact_block(self.full.get(ident) or {}) or {}
        for owner, need in self.needs_now():
            if owner != number:
                continue
            prop, _, value = need.partition(':')
            cap = self.sx_price_limit(need)
            if cap is not None and (self.price_of(ident) or cap + 1) <= cap:
                continue
            if need in self.ref_values and self.negated_ref(need):
                if self.clause_value(ident, prop, self.ref_values[need]) is False:
                    continue
                return False
            split = lambda text: set(re.sub('[,/;|]', ' ', _words(text)).split())
            barred = {'not', 'no', 'least', 'most', 'under', 'over', 'unlike', 'different', 'min', 'max', 'minimum', 'maximum'}
            if split(value) & barred:
                return False
            ways = [split(way) for way in re.split('\\s+or\\s+', value.strip(), flags=re.I)]
            ways = [way for way in ways if way and (not way & STATED_LOOSE)]
            if not ways:
                return False
            if not any((_names(_spelled(prop), _spelled(k)) and any((way <= split(str(v)) for way in ways)) for k, v in block.items())):
                return False
        return True

    def clause_value(self, ident: str, prop: str, value: str) -> bool | None:
        block = _sxfact_block(self.full.get(ident) or {}) or {}
        split = lambda text: set(re.sub('[,/;|]', ' ', _words(text)).split())
        want = split(value)
        held = [v for k, v in block.items() if _names(_spelled(prop), _spelled(k))]
        if not want or not held:
            return None
        return any((want <= split(str(v)) for v in held))

    def fuller_label(self, number: int, label: str) -> str:
        cat_key = self.sx_category_key()
        mine = _roots(self.items[number - 1].name)
        if len(mine) < 2 or mine <= _roots(label) or (not cat_key) or (self.items[number - 1].shelf and _roots(label) == _roots(self.items[number - 1].shelf)):
            return ''
        return self.label_holding(cat_key, mine)

    def label_holding(self, cat_key, mine):

        if 0:

            pass
        return next((seen for seen in sorted({str(r.get(cat_key) or '') for r in self.rows.values()}) if seen and mine <= _roots(seen)), '')

    def named_label(self, number: int, label: str) -> str:
        item = self.items[number - 1]
        cat_key = self.sx_category_key()
        wanted = _words(item.shelf or '')
        mine = _roots(item.name)
        if not wanted and cat_key and mine and (mine < _roots(label)):
            return next((str(r.get(cat_key)) for r in self.rows.values() if _roots(str(r.get(cat_key) or '')) == mine), '')
        return self.label_worded(wanted, cat_key, label)

    def label_worded(self, wanted, cat_key, label):

        if 0:

            pass
        if not wanted or not cat_key or _words(label) == wanted:
            return ''
        here = next((str(r.get(cat_key)) for r in self.rows.values() if _words(str(r.get(cat_key) or '')) == wanted), '')
        return here

    def line_faults(self, pointers: bool=False) -> list[str]:
        self.adopt_labels()
        cat_key = self.sx_category_key()
        ids = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        if not ids or not cat_key:
            return []
        sx_known, label, owner = self.line_kinds(cat_key, ids)
        faults: list[str] = []
        for n, item in enumerate(self.items, 1):
            if n not in sx_known:
                continue
            lines = [i for i in ids if n in owner[i]]
            if not lines:
                faults.append(f'item {n} ({item.name}) has no line in the cart')
            elif len([i for i in lines if owner[i] == [n]]) > 1:
                faults.append(f"item {n} ({item.name}) has {len(lines)} lines ({', '.join(lines)}); keep one")
            for i in lines:
                have = self.sx_held_units(i)
                if owner[i] == [n] and have != item.qty:
                    faults.append(f'{i} is held at {have} unit(s); item {n} ({item.name}) wants {item.qty}')
                fuller = self.fuller_label(n, label[i]) or self.named_label(n, label[i])
                if fuller:
                    faults.append(f'{i} is from {label[i]}, but the store has the label {fuller}, which names item {n} ({item.name}) in full: take the line from there')
        if len(sx_known) == len(self.items):
            for i in ids:
                if not owner[i]:
                    faults.append(f"{i} ({label[i] or 'unknown kind'}) is not a kind the shopper asked for: take it out")
        for i in ids:
            if self.sold_out(i):
                faults.append(f'{i} is sold out')
        for i in ids:
            for n in owner[i]:
                for prop, value in self.forbidden_values(n):
                    if self.clause_value(i, prop, value):
                        faults.append(f'{i} states {prop} "{value}", the value the shopper rules out for item {n} ({self.items[n - 1].name}): take a listing whose {prop} is another value')
        if pointers:
            faults += self.pointer_faults(ids, owner)
        return self.sx_price_faults(sx_known, ids, owner, faults)

    def line_kinds(self, cat_key, ids):
        label = {i: str((self.rows.get(i) or {}).get(cat_key) or '') for i in ids}
        sx_known = {n for n, item in enumerate(self.items, 1) if any((self.owns(item, str(r.get(cat_key) or '')) for r in self.rows.values()))}
        owner = {i: [n for n, item in enumerate(self.items, 1) if self.owns(item, label[i])] for i in ids}
        return (sx_known, label, owner)

    def sx_price_faults(self, sx_known, ids, owner, faults):
        caps = {n: cap for n in sorted(sx_known) for cap in [self.price_cap(n)] if cap is not None}
        if caps:
            self.know_prices()
        prices = {i: self.price_of(i) for i in ids}
        for n, cap in caps.items():
            for i in ids:
                if owner[i] == [n] and prices[i] is not None and (prices[i] > cap + 1e-09) and (not isinstance(self.budget, (int, float)) or prices[i] <= 10 * self.budget):
                    faults.append(f'{i} costs {prices[i]:g}, over the limit of {cap:g} the request sets for one {self.items[n - 1].name} (item {n}): take a listing of that kind at or under it')
        if isinstance(self.budget, (int, float)) and all((p is not None for p in prices.values())):
            if self.brief.get('budget_scope') == 'each':
                over = [i for i in ids if self.budget < prices[i] <= 10 * self.budget]
                faults += [f'{i} costs {prices[i]:g}, over the {self.budget:g} limit for each item' for i in over]
            else:
                total = sum((prices[i] * self.sx_held_units(i) for i in ids))
                if self.budget + 1e-09 < total <= 10 * self.budget:
                    faults.append(f'the total is {total:g}, over the budget of {self.budget:g}')
        return faults

    def pointer_faults(self, ids: list[str], owner: dict[str, list[int]]) -> list[str]:

        if 0:

            pass
        pages = {i for walk in self.walks.values() for i in walk.ids}
        faults: list[str] = []
        loose = STATED_LOOSE | {'not', 'no', 'same', 'as', 'different', 'least', 'most', 'under', 'over', 'unlike'}
        for i in ids:
            if i not in pages:
                continue
            for n in owner.get(i) or []:
                self.page_rule_faults(n, loose, i, faults)
        return faults

    def page_rule_faults(self, n, loose, i, faults):
        for number, need in self.needs_now():
            prop, _, value = need.partition(':')
            words = set(re.sub('[,/;|]', ' ', _words(value)).split())
            if number != n or need in self.ref_values or self.sx_price_limit(need) is not None or (not words) or words & loose or re.search('\\bor\\b', value, re.I):
                continue
            if self.clause_value(i, prop, value) is False:
                faults.append(f'{i} is a page the pointer chain went through, and its record does not state {prop.strip()} "{value.strip()}", which item {n} ({self.items[n - 1].name}) needs: a pointer page is a line only when it meets the stated rules; take a listing that states it')
                if i not in self.pointer_checked:
                    self.pointer_checked.add(i)
                    self.trace.append({'kind': 'pointer_cart_check', 'line': i, 'item': n, 'need': need[:80]})

class CartCheck:

    def _state(self) -> None:
        self._boot_cartcheck = 0
        self.checked: set[str] = set()
        self.offer_seen: dict[str, int] = {}
        self.gone: dict[str, int] = {}

    def check_key(self, ids: list[str]) -> str:

        if 0:

            pass
        return '|'.join(sorted(ids)) + f'#{self.version}'

    def rule_points(self, ids: list[str]) -> list[str]:
        points: list[str] = []
        for rule, numbers, prop, value in self.sx_rule_needs():
            for ident in ids:
                if numbers and self.item_number(ident) not in numbers:
                    continue
                self.sx_compound_point(ident, prop, value, points, rule)
        return points

    def sx_compound_point(self, ident, prop, value, points, rule):
        block = _sxfact_block(self.full.get(ident) or {}) or {}
        for key, held in block.items():
            if isinstance(held, str) and _rule_key(prop, _spelled(key)) and _sxand_compound(held, value):
                points.append(f'''{ident}, rule "{rule.strip()}": the attribute states {key}={held[:60]}, a value of its own that covers both sides, not "{value}" alone, so this line does not meet the rule's "{value}". The rule's condition reads the other way: a line whose attribute names a condition value among others (one element of a list, or one side of an "A and B" value) meets the condition, so the rule applies when another line of the cart states its condition that way''')
                break

    def sx_rule_needs(self) -> list[tuple[str, set[int], frozenset[str], str]]:
        out = []
        names = [(n, {w for w in _spelled(item.name) if len(w) >= 3}) for n, item in enumerate(self.items, 1)]
        for rule in _items(self.brief.get('rules')):
            if not isinstance(rule, str) or not re.search('\\b(?:if|when|whenever)\\b', rule, re.I):
                continue
            said = self.must_clause(rule)
            if not said or re.match('\\s*(?:if|when|whenever)\\b', said.group(1), re.I):
                continue
            words = _spelled(re.sub("'s?\\b|'", '', said.group(1)))
            value = re.split('\\b(?:if|when|whenever|unless)\\b', said.group(2), flags=re.I)[0].strip().lower()
            if re.search(OPEN_NOT, value, re.I) or not 0 < len(value.split()) <= 3:
                continue
            self.note_consequence(names, words, out, rule, value)
        return out

    def must_clause(self, rule):

        if 0:

            pass
        clauses = re.split('[,;]|\\bthen\\b', rule, flags=re.I)
        said = next((m for m in (re.search("([a-z][a-z0-9 &'-]*?)\\s+(?:must|has to|have to|needs? to|should)\\s+be\\s+([^.;]+)", c.strip(), re.I) for c in clauses) if m), None)
        return said

    def note_consequence(self, names, words, out, rule, value):

        if 0:

            pass
        numbers = {n for n, own in names if own and own <= words}
        prop = frozenset((w for w in words if not any((w in own for _, own in names))))
        if prop:
            out.append((rule, numbers, prop, value))

    def sx_check_points(self, ids: list[str]) -> list[str]:
        points: list[str] = self.rule_points(ids)
        pointed = {need for _, need in self.refs}
        tokens = lambda text: {_singular(w) for w in re.findall('[a-z0-9]+', str(text).lower())}
        for ident in ids:
            number = self.item_number(ident) or (1 if len(self.items) == 1 else 0)
            block = _sxfact_block(self.full.get(ident) or {})
            if not number or not block:
                continue
            item = self.items[number - 1]
            self.sx_need_points(item, tokens, pointed, block, points, ident)
        return points[:8]

    def sx_need_points(self, item, tokens, pointed, block, points, ident):
        for need in item.musts + item.told:
            prop, _, value = need.partition(':')
            wanted = tokens(value)
            if need in item.dropped or need in pointed or (not prop.strip()) or (not wanted):
                continue
            named = {k: v for k, v in block.items() if _names(_spelled(prop), _spelled(k)) or _names(_stem(prop), _stem(k))}
            limit = bool(re.search(POINT_LIMIT, value, re.I) and re.search('\\d', value))
            barred = bool(re.search(POINT_NOT, value, re.I)) and len(wanted) <= 4
            plain = not re.search(OPEN_NOT, value, re.I) and len(wanted) <= 3
            if not named and (limit or barred):
                points.append(f'{ident}, requirement "{need.strip()}": no attribute named like the property')
            elif named and plain and (not any((wanted & tokens(v) for v in named.values()))):
                points.append(f'{ident}, requirement "{need.strip()}": the attribute states ' + ', '.join((f'{k}={str(v)[:60]}' for k, v in list(named.items())[:3])))

    def active_changes(self) -> list[str]:
        lines: list[str] = []
        many = len(self.items) > 1
        for number, item in enumerate(self.items, 1):
            whose = f'item {number} ({item.name})' if many else item.name
            self.sx_dropped_changes(item, lines, whose)
            for entry in self.trace:
                if isinstance(entry, dict) and entry.get('kind') == 'name_word_dropped' and (entry.get('item') == number):
                    words = ' '.join(map(str, entry.get('words') or []))
                    lines.append(f'''{whose}: "{words}" dropped from the product name "{entry.get('was')}" (no longer required)''')
        return self.budget_change(lines)

    def sx_dropped_changes(self, item, lines, whose):
        live = [m for m in item.musts + item.told if m not in item.dropped]
        for need in dict.fromkeys(item.dropped):
            prop = need.split(':')[0]
            now = [m for m in live if prop.strip() and _same_property(m.split(':')[0], prop)]
            if now:
                lines.append(f'{whose}: changed {need.strip()} -> now ' + '; '.join((m.strip() for m in now)))
            else:
                lines.append(f'{whose}: dropped {need.strip()} (no longer required)')

    def budget_change(self, lines):

        if 0:

            pass
        first = self.brief.get('budget')
        if isinstance(first, str) and re.fullmatch('\\s*\\d+(\\.\\d+)?\\s*', first):
            first = float(first)
        if isinstance(first, (int, float)) and (not isinstance(first, bool)) and (first > 0) and (self.budget is not None) and (self.budget != first):
            lines.append(f"budget: the REQUEST's {first:g} no longer holds; now " + self.budget_text())
        return lines

    @_part
    def check_cart(self, ids: list[str] | None=None, limit: float | None=None) -> str:
        if limit is None:
            limit = self.limits.spend_soft
        lead = ids is not None
        ids = ids if lead else self.cart_ids()
        key = self.check_key(ids)
        if key in self.checked or not self.judges(limit) or (not ids):
            return ''
        self.checked.add(key)
        points, prompt = self.build_check_prompt(lead, ids)
        got = self.run_judged_check(limit, lead, prompt)
        self.trace.append({'kind': 'check', 'cart': ids, 'got': got, 'points': len(points)})
        ok = got.get('ok') if got else None
        if isinstance(ok, str):
            ok = {'true': True, 'false': False}.get(ok.strip().lower())
        if not got or not isinstance(ok, bool):
            if got:
                self.trace.append({'kind': 'check_unread', 'ok': _clip(got.get('ok'), 40)})
            self.checked.discard(key)
            return ''
        self.verdicts[key] = ok
        if ok:
            return ''
        self.leads = [i for i in self.leads if i not in ids]
        problems = [str(p) for p in _items(got.get('problems'))][:5]
        better = [str(b) for b in _items(got.get('better')) if str(b) in self.rows and (not self.sold_out(str(b)))][:4]
        text = 'A careful review says this cart is not right yet: ' + '; '.join(problems or ['see the requirements'])
        if better:
            text += '. Listings that look better: ' + ', '.join(better)
        return text + '. Fix the cart (or show the review is wrong by re-reading the records), then check out.'

    def build_check_prompt(self, lead, ids):
        prompt = (CHECK.replace(CHECK_FIT, CHECK_FIT_UNREAD) if self.bound else CHECK) + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.sx_ledger()
        changes = self.active_changes()
        if changes:
            prompt += '\n\n' + CHECK_CHANGES + '\n' + '\n'.join(('- ' + line for line in changes))
        if lead:
            quantity = '; '.join((f'item {n}: quantity {it.qty}' for n, it in enumerate(self.items, 1)))
            prompt += '\n\nCART (planned, judge these listings as if they were carted at the requested quantities: ' + quantity + '):\n' + ', '.join(ids)
        else:
            prompt += '\n\nCART:\n' + self.cart_text()
        prompt += "\n\nRECORDS OF THE CART'S LISTINGS:\n" + '\n'.join((f'{i}: ' + ('SOLD OUT (the store says it can no longer be bought). ' if self.sold_out(i) else '') + self.record_of(i) for i in ids))
        points = self.sx_check_points(ids)
        if points:
            prompt += '\n\nPOINTS TO JUDGE:\n' + CHECK_POINTS + '\n' + '\n'.join(('- ' + point for point in points))
        prompt += self.link_code_checks(ids)
        if self.brief.get('pick') in ('cheapest', 'most', 'least'):
            first = self.cheaper_review(ids)
            label = 'first, for each cart line, the read listings of its item cheaper than the line that state nothing against its requirements, cheapest first; then the others' if first else 'newest first'
            prompt += f'\n\nOTHER LISTINGS SEEN ({label}):\n' + self.sx_others(ids, 15, first)
        return (points, prompt)

    def run_judged_check(self, limit, lead, prompt):
        judges = self.judges(limit)
        got = None
        if len(judges) > 1 and (not lead) and (not self.audited) and (self.brief.get('pick') not in ('cheapest', 'most', 'least')):
            got = self.ask('check', prompt)
            if got:
                judges = [HEAVY] if got.get('ok') is False and HEAVY in self.judges(limit) else []
        if judges and (not self.no_credit):
            got = (self.ask('check', prompt, judges) if judges == [LIGHT] else self.ask('check.judges', prompt, judges)) or got
        return got

    def link_code_checks(self, ids: list[str]) -> str:
        lines = []
        if self.bound:
            lines_of = self.cart_ids() if set(ids) == set(self.cart_ids()) else list(ids)
            faults = self.fit_faults(lines_of)
            pairs = '; '.join((f'{self.items[p - 1].name} with {self.items[m - 1].name}' for p, m in self.bound))
            unread = self.sx_fit_unread(ids)
            sx_untested = [pair for pair, state in self.link_state(lines_of).items() if state == 'untested']
            said = self.links_said(faults, unread, sx_untested)
            if said:
                lines.append(f'part-series links ({pairs}): ' + said)
        live = {need for _, need in self.needs_now()}
        unread = self.unsatisfied_refs(live)
        if unread:
            lines.append('values still being read from the listings these requirements point at: ' + ' | '.join(unread[:4]))
        return "\n\nAURA'S CODE CHECKS:\n" + '\n'.join(lines) if lines else ''

    def links_said(self, faults, unread, sx_untested):
        said = '; '.join(faults) if faults else '' if unread or sx_untested else 'the code finds no line that breaks them'
        if unread:
            said += ('; ' if said else '') + 'the code could not read from these lines what they work with, so judge their fit from the two records: ' + '; '.join(unread[:6])
        if sx_untested and len(sx_untested) < len(self.bound):
            said += ('; ' if said else '') + 'the code did not test ' + '; '.join((f'{self.items[p - 1].name} with {self.items[m - 1].name}' for p, m in sx_untested)) + ' (these lines do not hold one line of the device and a line of the part), so judge that fit from the records'
        return said

    def offer_tool(self) -> str | None:

        if 0:

            pass
        return self.roles.get('offer') or self.roles.get('open')

    @_part
    def sx_read_cart_facts(self) -> None:
        facts = self.facts_tool()
        offer = self.offer_tool()
        target = self.sx_single_target(facts)
        if not facts or not target or facts == offer:
            return
        unread = [i for i in self.cart_ids() if (facts, i) not in self.facts_seen and i not in self.gone and ((facts, i) not in self.factless)]
        if not unread or self.left() < len(unread) + self.limits.reread_keep or self.rushed():
            return
        self.read_line_facts(unread, facts, target)

    def read_line_facts(self, unread, facts, target):
        if len(unread) > 1:
            self.sx_foresee(facts, target, unread, lambda ident: True, self.limits.group_steps)
        read = 0
        for ident in unread:
            if self.rushed():
                break
            reply = self.open_ids(facts, target, ident, False, True)
            if reply is None or self.finished:
                break
            read += 1
        self.trace.append({'kind': 'cart_facts', 'ids': unread, 'read': read})

    @_part
    def sx_reread_offers(self) -> str:
        tool = self.offer_tool()
        target = self.sx_single_target(tool)
        if not tool or not target:
            return ''
        since = max(self.step - 2, self.refused_at)
        stale = [i for i in self.cart_ids() if self.offer_seen.get(i, -99) < since and i not in self.gone]
        if not stale or self.left() < len(stale) + self.limits.reread_keep:
            return ''
        if len(stale) > 1 and (not self.rushed()):
            self.sx_foresee(tool, target, stale, lambda ident: True, self.limits.group_steps)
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
            self.sx_note_offer_change(reply, ident, tool, before, lines)
        self.trace.append({'kind': 'reread', 'ids': stale, 'changed': len(lines)})
        if lines:
            self.version += 1
        return '\n'.join(lines)

    def sx_note_offer_change(self, reply, ident, tool, before, lines):
        observation = reply.get('observation')
        self.offer_seen[ident] = self.step
        self.observe(tool, observation)
        after = self.rows.get(ident) or {}
        moved = [k for k, v in after.items() if k in before and before[k] != v and (not isinstance(v, (dict, list)))]
        if moved:
            lines.append(f"{ident} changed ({', '.join(moved[:4])}): {_dump(_clip(observation, 300))[:900]}")

    def swap_hint(self) -> str:
        lost = [i for i in self.cart_ids() if i not in self.gone and self.sold_out(i)]
        if not lost:
            return ''
        for ident in lost:
            self.gone[ident] = self.step
        self.leads = [i for i in self.leads if i not in lost]
        self.version += 1
        picks = self.sx_replacements(lost)
        return self.sx_swap_text(lost, picks)

    def sx_swap_text(self, lost, picks):
        text = f"[Aura] Sold out now: {', '.join(lost)} (the store shows it cannot be bought). It will not come back, so do not open it again."
        if picks and self.left() <= self.limits.swap_few:
            return text + f" Few steps are left: in this turn add {picks[0]} at the requested quantity and remove the sold-out line (two calls), then check out. Other listings already read that appear to fit: {', '.join(picks[1:]) or 'none'}."
        if picks and self.brief.get('pick') == 'cheapest':
            return text + f" Listings already read that appear to fit that item instead, cheapest first: {', '.join(picks)}. The pick rule is the cheapest, so unless you have already seen the whole fitting set, run one search under {picks[0]}'s price (the search's maximum price, if it has one) before you swap the sold-out line for the cheapest fitting listing."
        if picks:
            return text + f" Listings already read that appear to fit that item instead: {', '.join(picks)}. In this turn take the sold-out line out of the cart and add {picks[0]} at the requested quantity, then check out."
        return text + ' Remove that line from the cart and add the best other listing that fits; search for one if none you have read fits.'

    def find_sold(self) -> str:
        ids = [i for i in self.cart_ids() if i not in self.gone]
        if any((self.sold_out(i) for i in ids)):
            return ''
        if len(ids) == 1:
            self.unavailable.add(ids[0])
            return ''
        return self.sx_reread_offers() if ids else ''

    @_part
    def sx_replacements(self, lost: list[str]) -> list[str]:
        if not self.judges():
            return []
        records = []
        for ident in reversed(self.seen_order):
            if ident in lost or ident in self.gone or self.sold_out(ident):
                continue
            records.append(_dump(_clip(self.full.get(ident) or self.rows.get(ident), 200))[:1200])
            if len(records) >= 25:
                break
        if not records:
            return []
        prompt = self.swap_prompt(lost, records)
        got = self.ask('swap', prompt, self.judges()[::-1])
        fits: list[tuple[float, str]] = []
        for entry in _items((got or {}).get('fits')):
            ident = self.sx_take_fit(entry, lost, fits)
        ranked = [i for _, i in sorted(fits, key=lambda f: f[0])] if self.brief.get('pick') == 'cheapest' else [i for _, i in fits]
        self.trace.append({'kind': 'swap', 'lost': lost, 'fits': fits})
        return ranked[:4]

    def swap_prompt(self, lost, records):
        prompt = SWAP + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.sx_ledger()
        prompt += '\n\nSOLD-OUT CART LINE:\n' + '\n'.join((f'{i}: {self.record_of(i)}' for i in lost)) + '\n\nCART NOW:\n' + self.cart_text()
        prompt += '\n\nOTHER LISTING RECORDS SEEN (newest first):\n' + '\n'.join(records)
        return prompt

    def sx_take_fit(self, entry, lost, fits):
        ident = str(entry.get('id') if isinstance(entry, dict) else entry)
        price = entry.get('price') if isinstance(entry, dict) else None
        if ident in self.rows and ident not in lost and (ident not in self.gone) and (ident not in self.cart_ids()) and (ident not in [i for _, i in fits]):
            fits.append((float(price) if isinstance(price, (int, float)) and (not isinstance(price, bool)) else float('inf'), ident))
        return ident

class CartFill:

    def _state(self) -> None:
        self._boot_cartfill = 0
        self.refused_at = -1
        self.refused_cart: dict[str, int] = {}
        self.again_at = -1
        self.built: list[str] = []
        self.dropped: set[str] = set()
        self.verdicts: dict[str, bool] = {}
        self.buys = 0

    def fill_short_cart(self) -> bool:
        bound = {n for pair in self.bound for n in pair}
        each = self.brief.get('budget_scope') == 'each'
        self.know_prices()
        for number in self.missing_items():
            item = self.items[number - 1]
            pick = self.clause_fit(number, self.cart_lines) if number not in bound else None
            pick = self.affordable_pick(pick, each, item)
            if not pick or not self.set_cart({**{i: self.cart_lines[i] for i in self.cart_ids() if i in self.cart_lines}, pick: item.qty}, 1):
                return False
            self.trace.append({'kind': 'filled_line', 'item': number, 'line': pick})
        return True

    def affordable_pick(self, pick, each, item):
        if pick and isinstance(self.budget, (int, float)):
            held = sum(((self.price_of(i) or 0.0) * (self.sx_held_units(i) or 0) for i in self.cart_ids()))
            cost = (self.price_of(pick) or 0.0) * (1 if each else item.qty)
            if cost + (0.0 if each else held) > self.budget + 1e-09:
                pick = None
        return pick

    def restore_empty_cart(self) -> bool:
        if not self.roles.get('cart') or self.cart_ids() or self.cart_lines or self.bound or (not self.know_prices()):
            return False
        each = self.brief.get('budget_scope') == 'each'
        capped = isinstance(self.budget, (int, float))
        return self.cart_stated_fits(each, capped)

    def cart_stated_fits(self, each, capped):
        picks: dict[str, int] = {}
        spend = 0.0
        for number, item in enumerate(self.items, 1):
            pick = self.clause_fit(number, picks)
            if not pick:
                return False
            picks[pick] = item.qty
            cost = (self.price_of(pick) or 0.0) * (1 if each else item.qty)
            if capped and each and (cost > self.budget + 1e-09):
                return False
            spend += cost
        if capped and (not each) and (spend > self.budget + 1e-09) or not self.set_cart(picks, 2):
            return False
        self.trace.append({'kind': 'filled_empty_cart', 'lines': picks})
        return True

    def early_line(self) -> str:
        cart = self.roles.get('cart')
        if self.early_lined or not cart or self.brief.get('pick') != 'cheapest' or self.finished or self.rushed() or self.cart_touched or self.cart_ids() or self.cart_lines or self.buys or (self.refused_at >= 0) or self.bound:
            return ''
        if not self.asked and self.roles.get('ask') and (self.msgs_free() > 0):
            return ''
        left = self.left()
        if left > self.max_steps - self.max_steps // self.limits.early_line_share or left <= self.closing_keep() + self.limits.scan_keep:
            return ''
        each = self.brief.get('budget_scope') == 'each'
        capped = isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool))
        picks: dict[str, int] = {}
        spend = 0.0
        for number, item in enumerate(self.items, 1):
            pick = self.clause_fit(number, picks)
            if not pick:
                return ''
            picks[pick] = item.qty
            cost = (self.price_of(pick) or 0.0) * (1 if each else item.qty)
            if capped and each and (cost > self.budget + 1e-09):
                return ''
            spend += cost
        calls = self.sx_cart_calls(picks, [])
        if capped and (not each) and (spend > self.budget + 1e-09) or not calls or len(calls) + self.closing_keep() + self.limits.scan_keep >= left:
            return ''
        return self.sx_cart_early_lines(calls, cart, picks, left)

    def sx_cart_early_lines(self, calls, cart, picks, left):
        self.early_lined = True
        done = 0
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                break
            reply = self.see(cart, args)
            if reply is None:
                break
            done += 1
            self.sx_note_cart(cart, args, reply.get('observation'))
            self.cart_said = _dump(reply.get('observation'))
            if self.finished:
                break
        lines = [i for i in self.cart_ids() if not self.sold_out(i) and i not in self.dropped]
        if len(lines) >= len(self.built):
            self.built = lines
        self.trace.append({'kind': 'early_line', 'lines': picks, 'left': left, 'calls': done})
        if not done:
            return ''
        return '\n[Aura] Aura put ' + ', '.join((self.priced(i) for i in picks)) + f' in the cart as provisional lines ({done} step(s)): each record states every requirement, and a store notice tied to the cart now comes while steps remain. The pick is still the cheapest fitting listing: keep comparing, and swap a line when a cheaper fitting listing turns up.'

    @_soft('')
    def plan_holds(self, lines: dict[str, int]) -> str:
        if self.verdicts.get(self.check_key(list(lines))) is False:
            return 'the cart check found a problem with these lines'
        links = self.fit_faults(list(lines)) if self.bound else []
        if links:
            return 'a link between the lines fails: ' + '; '.join(links[:2])
        return self.sx_budget_or_words_hold(lines)

    def sx_budget_or_words_hold(self, lines):
        prices = {i: self.price_of(i) for i in lines}
        if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) and (not any((p is None for p in prices.values()))):
            if self.brief.get('budget_scope') == 'each':
                over = [i for i in lines if self.budget + 1e-09 < (prices[i] or 0.0) <= 10 * self.budget]
                if over:
                    return f"{', '.join(over)} over the {self.budget:g} limit for each item"
            else:
                total = sum(((prices[i] or 0.0) * n for i, n in lines.items()))
                if self.budget + 1e-09 < total <= 10 * self.budget:
                    return f'the total {total:g} is over the budget of {self.budget:g}'
        gaps = self.near_lines(list(lines), 'completion')
        first = next(iter(gaps), '')
        return f'{first} does not state "{gaps[first]}" in its own words' if first else ''

    def sx_review_entries(self, cheapest: bool) -> list[tuple[int | None, list[str]]]:
        entries: list[tuple[int | None, list[str]]] = []
        for number, ids in self.lead_items.items():
            found = re.search('\\d+', str(number))
            index = int(found.group()) if found else 1 if len(self.items) == 1 else None
            live = [i for i in ids if not self.sold_out(i) and i not in self.dropped]
            entries.append((index, [self.confirmed] if self.confirmed in live else sorted(live, key=self.price_rank) if cheapest else live))
        return entries

    def sx_link_plan(self, entries: list[tuple[int | None, list[str]]], sx_build: Any, cheapest: bool) -> tuple[dict[str, int], dict[str, int]] | None:
        if not self.bound:
            return None
        linked = {n for pair in self.bound for n in pair}
        vary = [k for k, (index, options) in enumerate(entries) if index in linked and len(options) > 1]
        first = [options[0] if options else None for _, options in entries]
        if not vary:
            return None
        base = sx_build(first)
        if not self.fit_faults(list({**base[1], **base[0]})):
            return None
        choices = self.combo_choices(vary, entries)
        best: tuple[float, int] | None = None
        found = None
        for order, combo in enumerate(itertools.product(*choices)):
            keep, lines, plan = self.combo_plan(first, vary, combo, sx_build)
            if len(plan) + len(keep) < len(base[0]) + len(base[1]) or self.fit_faults(list(lines)):
                continue
            total = sum((self.price_rank(i) * n for i, n in lines.items())) if cheapest else 0.0
            if best is None or (total, order) < best:
                best, found = ((total, order), (plan, keep))
            if not cheapest:
                break
        self.trace.append({'kind': 'link_plan', 'tried': order + 1, 'plan': found[0] if found else None})
        return found

    def combo_choices(self, vary, entries):

        if 0:

            pass
        width = max(2, round(self.limits.link_combos ** (1.0 / len(vary))))
        while width > 1 and width ** len(vary) > self.limits.link_combos:
            width -= 1
        choices = [entries[k][1][:width] for k in vary]
        return choices

    def combo_plan(self, first, vary, combo, sx_build):
        picks = list(first)
        for k, pick in zip(vary, combo):
            picks[k] = pick
        plan, keep = sx_build(picks)
        lines = {**keep, **plan}
        return (keep, lines, plan)

    @_part
    def fill_cart_lines(self) -> str:
        cart, buy = (self.roles.get('cart'), self.roles.get('buy'))
        if self.completed or not (self.confirmed or self.lead_items) or (self.confirmed and self.sold_out(self.confirmed)) or (not cart) or (not buy):
            return ''
        self.completed = True
        cheapest = self.brief.get('pick') == 'cheapest'
        cat_key = self.sx_category_key()

        def kind(ident: str) -> str:

            if 0:

                pass
            return self.row_kind(ident, cat_key) if cat_key else ident
        entries = self.sx_review_entries(cheapest)
        now = self.cart_ids()

        def sx_build(picks: list[str | None]) -> tuple[dict[str, int], dict[str, int]]:
            plan: dict[str, int] = {}
            for (index, _), pick in zip(entries, picks):
                if pick and index and (1 <= index <= len(self.items)) and (kind(pick) not in {kind(p) for p in plan}):
                    plan[pick] = self.items[index - 1].qty
            keep = {i: self.cart_lines.get(i, 1) for i in now if i not in plan and (not self.sold_out(i)) and (kind(i) not in {kind(p) for p in plan})}
            return (plan, keep)
        plan, keep = sx_build([options[0] if options else None for _, options in entries])
        if self.confirmed and self.confirmed not in plan:
            return ''
        drop = [i for i in now if i not in plan and i not in keep]
        if len(plan) + len({kind(i) for i in keep}) < len(self.items):
            return ''
        lines = {**keep, **plan}
        calls = self.sx_cart_calls(lines, drop)
        if not calls or len(calls) + 1 > self.left():
            return ''
        self.open_fact_pages(list(lines), len(calls) + self.limits.cart_facts_keep)
        self.expose_refs(list(lines), len(calls) + self.limits.cart_facts_keep)
        linked = self.sx_link_plan(entries, sx_build, cheapest)
        if linked is not None and linked[0] != plan:
            plan, keep = linked
            drop = [i for i in now if i not in plan and i not in keep]
            lines = {**keep, **plan}
            calls = self.sx_cart_calls(lines, drop)
            if self.confirmed and self.confirmed not in plan or len(plan) + len({kind(i) for i in keep}) < len(self.items) or (not calls) or (len(calls) + 1 > self.left()):
                return ''
            self.open_fact_pages(list(lines), len(calls) + self.limits.cart_facts_keep)
            self.expose_refs(list(lines), len(calls) + self.limits.cart_facts_keep)
        self.check_cart(list(lines), self.limits.spend_hard)
        if self.confirmed and (not self.verdicts.get(self.check_key(list(lines)))):
            return ''
        held = self.plan_holds(lines)
        if held:
            self.trace.append({'kind': 'review_bought_held', 'why': held, 'lines': lines, 'confirmed': self.confirmed})
            return ''
        return self.sx_carry_plan(lines, calls, cart, buy, drop)

    def sx_carry_plan(self, lines, calls, cart, buy, drop):
        self.trace.append({'kind': 'review_bought', 'lines': lines, 'confirmed': self.confirmed})
        done = []
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                return ''
            reply = self.act(cart, args)
            if reply is None or self.finished:
                return ''
            self.sx_note_cart(cart, args, reply.get('observation'))
            self.observe(cart, reply.get('observation'))
            done.append(_dump(args))
        faults = []
        args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
        if faults:
            return ''
        replies = []
        for attempt in range(2):
            if attempt:
                self.sx_reread_offers()
                self.check_cart(list(lines), self.limits.spend_hard)
                if self.confirmed and (not self.verdicts.get(self.check_key(list(lines)))) or self.left() < 1 or self.finished or any((self.sold_out(i) for i in lines)):
                    break
                held = self.plan_holds(lines)
                if held:
                    self.trace.append({'kind': 'review_bought_held', 'why': held, 'lines': lines, 'confirmed': self.confirmed, 'attempt': attempt})
                    break
            go, said = self.gate('order')
            if said:
                replies.append(said)
            if not go:
                break
            reply = self.act(buy, args)
            self.trace.append({'kind': 'completed', 'lines': lines, 'drop': drop, 'reply': _clip(reply, 200)})
            if reply is None:
                break
            self.buys += 1
            if not reply.get('finished'):
                self.refused_at = self.step
            self.observe(buy, reply.get('observation'))
            replies.append(self.show(reply.get('observation')))
            if self.finished or reply.get('finished'):
                break
        if not replies:
            return ''
        why = f'the independent check confirmed {self.confirmed}' if self.confirmed else 'the review named a fit for every item'
        return 'Not run (Aura acted instead): ' + why + ', so Aura set the cart (' + '; '.join(done) + ') and checked out. Store reply: ' + ' | then: '.join(replies)

class Cart(CartGate, CartLines, CartFit, CartCheck, CartFill):

    def _state(self) -> None:
        self._boot_cart = 0
        CartGate._state(self)
        CartLines._state(self)
        CartFit._state(self)
        CartCheck._state(self)
        CartFill._state(self)

class Ending:

    def _state(self) -> None:
        self._boot_ending = 0
        self.audited = False
        self.audit_mark: str | None = None
        self.late_mark: str | None = None
        self.leads: list[str] = []
        self.refuse_blocks = 0
        self.pushed = False
        self.late_held = False
        self.lead_items: dict[str, list[str]] = {}
        self.confirmed: str | None = None
        self.completed = False

    def audit(self) -> str:
        mark = self.state_mark()
        if self.audit_mark == mark or not self.judges():
            return ''
        self.audited, self.audit_mark = (True, mark)
        self.lead_items = {}
        before = len(self.model_rows)
        got = self.audit_tool_call()
        named = self.audit_fits(got)
        got, named = self.review_opened(named, got)
        if not got and (not any(('in' in row for row in self.model_rows[before:]))):
            self.audit_mark = None
        named = self.whole_order(named)
        if not named:
            return ''
        self.lead_items = named
        self.leads = [i for ids in named.values() for i in ids]
        return 'A careful review thinks these listings may fit: ' + '; '.join((f"item {k}: {', '.join(v)}" for k, v in named.items())) + (f" ({got.get('reason')})" if got.get('reason') else '') + '. Open them and buy what truly fits; end without a purchase only if each one fails.'

    def review_opened(self, named, got):
        if not named:
            rows = [str(i) for i in _items((got or {}).get('open')) if str(i) in self.rows and str(i) not in self.opened and (not self.sold_out(str(i)))]
            if rows and self.sx_open_rows(rows):
                got = self.audit_tool_call()
                named = self.audit_fits(got)
        return (got, named)

    def whole_order(self, named: dict[str, list[str]]) -> dict[str, list[str]]:

        if 0:

            pass
        without = sorted(set(self.unheld_items()) - {_item_number(k) for k in named}) if named and len(self.items) > 1 else []
        if without:
            self.trace.append({'kind': 'review_short', 'named': sorted(named), 'without': without})
            return {}
        return named

    @_soft(str)
    def late_review(self) -> str:
        mark = self.state_mark()
        if self.late_mark == mark or self.finished or (not self.judges()):
            return ''
        self.late_mark = mark
        if self.left() < len(self.items) + self.tail() + 1:
            return ''
        got = self.audit_tool_call()
        named = {k: [i for i in v if i in self.full and i not in self.dropped] for k, v in self.audit_fits(got).items()}
        named = {k: v for k, v in named.items() if v}
        if len(named) < len(self.audit_scope() or self.items):
            return ''
        return self.sx_late_lead(named, got)

    def sx_late_lead(self, named, got):
        self.leads = [i for ids in named.values() for i in ids]
        self.lead_items = named
        self.trace.append({'kind': 'late_review', 'named': named})
        return 'A careful review of listings already opened thinks these fit the request: ' + '; '.join((f"item {k}: {', '.join(v)}" for k, v in named.items())) + (f" ({got.get('reason')})" if (got or {}).get('reason') else '') + f'. {self.left()} steps are left: put the first one of each item in the cart at the requested quantity and check out. End without a purchase only if each named listing clearly breaks what the request asks.'

    def audit_scope(self) -> list[int]:
        cat_key = self.sx_category_key()
        if len(self.items) < 2 or not cat_key or (not self.unheld_items()):
            return []
        scope = self.items_off_cart(cat_key)
        unread = self.unsatisfied_refs({need for _, need in self.needs_now()})
        if len(scope) == len(self.items) or any((n in scope and need in unread for n, need in self.refs)):
            return []
        return scope

    def items_off_cart(self, cat_key):
        sx_labels = [str((self.rows.get(i) or {}).get(cat_key) or '') for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        scope = [n for n, item in enumerate(self.items, 1) if not any((self.owns(item, label) for label in sx_labels))]
        return scope

    def audit_record(self, ident: str) -> str:
        sx_record = self.full.get(ident) if ident in self.full else None
        return 'OPENED ' + _dump(_clip(sx_record, 200))[:1200] if sx_record else 'ROW ' + _dump(_clip(self.rows.get(ident), 120))[:500]

    @_soft(set)
    def sx_audit_judged(self, order: list[str]) -> set[str]:
        cat_key = self.sx_category_key()
        budget = self.budget if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) else None
        out = set()
        for ident in order:
            label = str((self.rows.get(ident) or self.full.get(ident) or {}).get(cat_key) or '') if cat_key else ''
            price = self.price_of(ident)
            if self.buyable(ident) and (not label or self.owner_of(label) > 0) and (budget is None or price is None or price <= budget + 1e-09):
                out.add(ident)
        return out

    def sx_audit_prompt(self, scope: list[int]) -> str:
        order = [i for i in sorted(reversed(self.seen_order), key=lambda i: i not in self.full) if not self.sold_out(i)]
        head, cart = (AUDIT, '')
        if scope:
            cart, head, order = self.sx_scoped_review(scope, order, head)
        title = self.title_key()
        judged = self.sx_audit_judged(order)
        more, records, used = self.sx_records_shown(order, judged, title)
        self.trace.append({'kind': 'audit_records', 'full': len(records), 'judged': len(judged), 'names': len(more), 'chars': used})
        if not records:
            return ''
        near = set(scope) | {main for part, main in self.bound if part in scope} | {part for part, main in self.bound if main in scope}
        prompt = head + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.sx_ledger(sources=True, only=near) + cart
        prompt += '\n\nLISTING RECORDS SEEN (newest first):\n' + '\n'.join(records)
        if more:
            prompt += '\n\nMORE ROWS SEEN, NOT OPENED (id | price | name; name one under "open" to have it opened):\n' + '\n'.join(more)
        return prompt

    def sx_scoped_review(self, scope, order, head):
        cat_key = self.sx_category_key()

        def owners(ident: str) -> list[int]:

            if 0:

                pass
            label = str((self.rows.get(ident) or self.full.get(ident) or {}).get(cat_key) or '')
            return [n for n, item in enumerate(self.items, 1) if self.owns(item, label)]
        loose = [n for n in scope if n not in self.unheld_items()]
        lines = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0]
        order = [i for i in order if i not in lines and (any((n in scope for n in owners(i))) or (loose and (not owners(i))))]
        head += AUDIT_PART.replace('{names}', ', '.join((f'item {n} ({self.items[n - 1].name})' for n in scope)))
        cart = '\n\nIN THE CART (chosen already, not under review):\n' + '\n'.join((t for t in [self.sx_cart_account().split('] ', 1)[-1]] + [self.audit_record(i) for i in lines] if t))
        return (cart, head, order)

    def sx_records_shown(self, order, judged, title):
        records, shown, used = ([], set(), 0)
        for at, ident in enumerate(order):
            text = self.audit_record(ident)
            if at >= AUDIT_RECORDS and (ident not in judged or used + len(text) > AUDIT_CHARS):
                continue
            records.append(text)
            shown.add(ident)
            used += len(text)
        more = [f"{ident} | {self.price_of(ident)} | {str((self.rows.get(ident) or {}).get(title) or '')[:AUDIT_NAME]}" for ident in order if ident not in shown][:AUDIT_MORE] if title else []
        return (more, records, used)

    @_part
    def audit_tool_call(self) -> dict[str, Any] | None:
        scope = self.audit_scope()
        prompt = self.sx_audit_prompt(scope)
        if not prompt:
            return None
        judges = self.judges()
        got = self.ask('audit', prompt, [LIGHT] if judges else [], AUDIT_TOKENS if self.model_room() >= self.limits.audit_room else 4000)
        got = self.dear_review(judges, scope, got, prompt)
        self.trace.append({'kind': 'audit', 'got': got, **({'about': scope} if scope else {})})
        return got

    def dear_review(self, judges, scope, got, prompt):

        if 0:

            pass
        if HEAVY in judges and (not scope) and (not self.no_credit) and (not self.audit_fits(got)):
            guess = self.heavy_guess(prompt)
            if self.cost + guess <= self.limits.spend_hard:
                got = self.ask('audit.dear', prompt) or got
            else:
                self.trace.append({'kind': 'dear_review_skipped', 'guess': round(guess, 4), 'cost': round(self.cost, 4)})
        return got

    def audit_fits(self, got: dict[str, Any] | None) -> dict[str, list[str]]:
        fits = (got or {}).get('fits')
        if not isinstance(fits, dict):
            return {}
        named = self.named_fits(fits)
        bad = self.sx_aside_breaks(got)
        scope = self.audit_scope()
        return {k: v for k, v in named.items() if v and _item_number(k) not in bad and (not scope or _item_number(k) in scope)}

    def named_fits(self, fits):

        if 0:

            pass
        named = {str(k): [str(i) for i in _items(v) if str(i) in self.rows and (not self.sold_out(str(i)))][:4] for k, v in fits.items()}
        held = self.near_lines([i for ids in named.values() for i in ids], 'review')
        named = {k: [i for i in ids if i not in held] for k, ids in named.items()}
        return named

    def sx_aside_breaks(self, got: dict[str, Any] | None) -> set[int | None]:
        bad: set[int | None] = set()
        entries = [e for e in _items((got or {}).get('set_aside')) if isinstance(e, dict)]
        for entry in entries:
            said = _bare_need(entry.get('requirement'))
            number = _item_number(entry.get('item'))
            if number is not None and (not 1 <= number <= len(self.items)):
                number = None
            if number is None and len(self.items) == 1:
                number = 1
            numbers = [number] if number is not None else list(range(1, len(self.items) + 1))
            found = self.sx_aside_hits(numbers, said, number, bad)
            if not found:
                bad.update(numbers)
                bad.add(None)
        if bad:
            self.trace.append({'kind': 'aside_refused', 'items': sorted((str(b) for b in bad)), 'set_aside': entries[:6]})
        return bad

    def sx_aside_hits(self, numbers, said, number, bad):
        found = False
        for n in numbers:
            item = self.items[n - 1]
            live = [m for m in item.musts + item.told if m not in item.dropped]
            hit = [m for m in live if said and (_bare_need(m) == said or (len(said) >= 6 and (said in _bare_need(m) or _bare_need(m) in said)))]
            found = found or bool(hit)
            if number is not None and (not hit) or any((self.source_of(n, m) != SOURCES[0] for m in hit)):
                bad.add(n)
        return found

    def is_buy(self, name: str, args: dict[str, Any]) -> bool:

        if 0:

            pass
        if name != self.roles.get('buy'):
            return False
        fixed = self.brief.get('buy_args') if isinstance(self.brief.get('buy_args'), dict) else {}
        return all((args.get(k) == v for k, v in fixed.items()))

    def is_refuse(self, name: str, args: dict[str, Any]) -> bool:

        if 0:

            pass
        if name != self.roles.get('refuse'):
            return False
        fixed = self.brief.get('refuse_args') if isinstance(self.brief.get('refuse_args'), dict) else {}
        return all((args.get(k) == v for k, v in fixed.items()))

    def sx_quiet(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        out = dict(args)
        for key, spec in props.items():
            if not isinstance(spec, dict) or 'string' not in _kinds(spec) or 'enum' in spec:
                continue
            value = out.get(key)
            if value is None and key not in (schema.get('required') or []):
                continue
            self.plain_decline(value, out, key, spec)
        return out

    def plain_decline(self, value, out, key, spec):
        text = str(value or '')
        named = any((ident in text for ident in self.rows)) or self.brief.get('quiet_decline') is not False
        if named or not text:
            out[key] = 'Sorry, nothing in the store meets all of your requirements, so I will not buy anything.'[:spec.get('maxLength', 200)]

    def can_refuse(self) -> bool:
        refuse = self.roles.get('refuse')
        if not refuse:
            return False
        faults: list[str] = []
        _shape(self.sx_quiet(refuse, dict(self.brief.get('refuse_args') or {})), self.schemas.get(refuse), 'args', faults)
        return not faults

    def _ensure_cart_before_end(self, where: str) -> bool:
        if self.finished or self.broke or self.left() <= 0:
            return False
        touched = False
        if self.buys == 0 and (not self.cart_ids()) and (not self.cart_lines):
            if self.restore_empty_cart():
                touched = True
        if self.missing_items() and (not self.finished):
            if self.fill_short_cart():
                touched = True
        if touched:
            self.trace.append({'kind': 'ensure_cart', 'where': where, 'lines': self.cart_ids() or list(self.cart_lines)})
        return touched

    def episode_cart_safety(self, where: str) -> None:
        if self.finished or self.broke:
            return
        self._ensure_cart_before_end(where)
        if self.finished or self.left() <= 0:
            return
        fresh, holding = self.cart_blocked()
        if not holding or not self.roles.get('buy'):
            return
        if not self.whole_cart(holding):
            return
        faults: list[str] = []
        buy = self.roles.get('buy')
        args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
        if faults or not buy:
            return
        reply = self.act(buy, args)
        self.trace.append({'kind': 'episode_cart_safety', 'where': where, 'reply': _clip(reply, 200)})

    def bare_finish(self) -> None:
        if self.finished or self.broke or self.left() <= 0:
            return
        self._ensure_cart_before_end('bare_finish')
        buy, refuse = (self.roles.get('buy'), self.roles.get('refuse'))
        holding = bool(self.cart_lines) or bool(self.cart_ids())
        for tool, key, kind in ((buy, 'buy_args', 'bare_buy'), (refuse, 'refuse_args', 'bare_refuse')):
            if not tool or (kind == 'bare_buy' and (not holding)):
                continue
            faults: list[str] = []
            args = _shape(dict(self.brief.get(key) or {}), self.schemas.get(tool), 'args', faults)
            if faults:
                continue
            reply = self.act(tool, args)
            self.trace.append({'kind': kind, 'reply': _clip(reply, 200)})
            if self.finished or self.left() <= 0:
                return

    @_part
    def finish(self, again: bool=False) -> str:
        if self.finished or self.broke or self.left() <= 0:
            return ''
        self._ensure_cart_before_end('finish')
        buy, refuse = (self.roles.get('buy'), self.roles.get('refuse'))
        fresh, holding = self.cart_blocked()
        whole = self.whole_cart(holding)
        if self.finished or self.left() <= 0:
            return ''
        if whole and buy and (holding or (self.cart_touched and (not fresh) and (self.left() >= self.limits.blind_buy_steps))):
            placed = self.place_order(buy, again)
            if placed is not None:
                return placed
        if buy and refuse and (not self.order_sent) and self.rescue_before_decline():
            placed = self.place_order(buy, again)
            if placed is not None:
                return placed
        return self.decline_force(refuse)

    def place_order(self, buy: str, again: bool) -> str | None:
        faults: list[str] = []
        args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
        if faults:
            return None
        self.pick_round(True)
        if self.pick_flagged and self.shortfall_guard(True):
            self.pick_round(True)
        if self.finished or self.left() <= 0:
            return ''
        if self.pick_flagged:
            ended = self.end_for_mismatch()
            if ended:
                return '' if self.finished else ended
        if self.left() >= self.limits.gate_steps:
            go, said = self.gate('order')
            if not go:
                self.trace.append({'kind': 'forced_buy_held', 'again': again, 'said': said[:300]})
                if again and (not self.finished) and (self.left() > 0):
                    return "the shopper's reply held the order: " + said
        if self.finished or self.left() <= 0:
            return ''
        self.order_sent = True
        reply = self.act(buy, args)
        self.trace.append({'kind': 'force_purchase', 'reply': _clip(reply, 200)})
        if self.finished or self.left() <= 0:
            return ''
        if reply is not None and again:
            self.buys += 1
            self.refused_at = self.step
            self.observe(buy, reply.get('observation'))
            return 'the checkout was refused: ' + self.show(reply.get('observation'))
        return None

    def cart_blocked(self):
        fresh = self.cart_view is not None and self.cart_seen_at >= self.cart_at
        holding = bool(self.cart_ids()) if fresh else bool(self.cart_lines)
        if not holding and self.buys == 0 and (self.left() >= len(self.items) + self.limits.fill_cart_keep) and self.restore_empty_cart():
            fresh = self.cart_view is not None and self.cart_seen_at >= self.cart_at
            holding = bool(self.cart_ids()) if fresh else bool(self.cart_lines)
        return (fresh, holding)

    def whole_cart(self, holding):
        whole = True
        if holding and len(self.items) >= 2:
            whole = self.fill_short_cart() or not self.can_refuse()
            if whole and len(self.cart_ids()) >= 2:
                self.open_fact_pages(self.cart_ids(), self.tail())
                if self.left() >= self.limits.last_facts_steps and self.model_room() > self.limits.last_facts_room:
                    self.expose_refs(self.cart_ids(), self.tail())
            if not whole:
                self.trace.append({'kind': 'short_cart_refused', 'lines': self.cart_ids()})
        return whole

    def decline_force(self, refuse):
        # FORK:DECLINE_RESCUE
        if refuse:
            faults = []
            args = _shape(self.sx_quiet(refuse, dict(self.brief.get('refuse_args') or {})), self.schemas.get(refuse), 'args', faults)
            if not faults:
                if self.left() >= self.limits.gate_steps:
                    self.gate('end')
                if self.finished or self.left() <= 0:
                    return ''
                reply = self.act(refuse, args)
                self.trace.append({'kind': 'forced_refuse', 'reply': _clip(reply, 200)})
                if reply is not None and (not self.finished):
                    self.observe(refuse, reply.get('observation'))
                    return 'ending without a purchase was refused: ' + self.show(reply.get('observation'))
        return ''

FIGURE = '(\\d[\\d,]*(?:\\.\\d+)?)\\s*([a-z"\']{0,12})'
LEAN_WORDS = '^\\s*(?:not|no|other than|except|excluding|without)\\s+'
FLOOR_WORDS = '\\b(?:at least|no (?:less|fewer) than|or (?:more|higher|greater)|min(?:imum)?|more than|over|above)\\b'
CEIL_WORDS = '\\b(?:at most|no more than|up to|or (?:less|fewer|lower)|max(?:imum)?|less than|fewer than|under|below)\\b'
STRICT_WORDS = '\\b(?:more than|less than|fewer than|over|under|above|below)\\b'
POINTS_AT = '\\b(?:unlike|same as|listing|page|shown|between|alongside)\\b'
SPAN_FIGURES = '\\d\\s*(?:-|to|x|by)\\s*\\d'
ASK_AVOID = '\\b(?:brand|make|maker|manufacturer|seller|sold by|vendor|shop|merchant|retailer|supplier)\\b'
RANKED = ('cheapest', 'most', 'least')
PICK_ROUNDS = 3
PICK_OPENS = 3
PICK_JUDGES = 2

def _first_figure(text: Any) -> tuple[float, str] | None:
    found = re.search(FIGURE, str(text).lower())
    if not found:
        return None
    try:
        return (float(found.group(1).replace(',', '')), found.group(2).strip())
    except ValueError:
        return None

def _need_kind(value: str) -> tuple[str, str]:
    text = ' '.join(str(value).split())
    lean = re.match(LEAN_WORDS, text, re.I)
    if lean:
        return ('without', text[lean.end():])
    if re.search(POINTS_AT, text, re.I):
        return ('loose', text)
    floor, ceil = (re.search(FLOOR_WORDS, text, re.I), re.search(CEIL_WORDS, text, re.I))
    if not floor and (not ceil):
        return ('plain', text)
    if _first_figure(text) and bool(floor) != bool(ceil):
        return ('floor' if floor else 'ceil', text)
    return ('loose', text)

class PickDesk:

    def _state(self) -> None:
        self._boot_pickdesk = 0
        self.pick_rounds = 0
        self.pick_mark: str | None = None
        self.pick_flagged: list[int] = []
        self.pick_cache: dict[str, bool | None] = {}
        self.guard_broadened: set[int] = set()
        self.guard_asked = False
        self.guard_calls = 0
        self.rescue_asked = False
        self.rescue_tries = 0
        self.rescue_mark: str | None = None
        self.order_sent = False

    def pick_stamp(self) -> str:
        return _dump([sorted(self.cart_ids()), len(self.full), len(self.rows), self.version, sorted(self.gone)])

    def held_values(self, ident: str, prop: str) -> list[str]:
        block = _sxfact_block(self.viewed(ident) or {}) or {}
        return [str(v) for k, v in block.items() if _names(_spelled(prop), _spelled(k))]

    def listing_words(self, ident: str) -> set[str]:
        return _text_words(_dump(self.rows.get(ident) or {}) + ' ' + _dump(self.full.get(ident) or {}))

    def need_verdict(self, ident: str, need: str, words: set[str]) -> bool | None:
        prop, _, value = need.partition(':')
        if not prop.strip() or not value.strip() or need in self.ref_values or (self.sx_price_limit(need) is not None):
            return None
        if any((need == m for _, m in self.refs)) or self.viewed(ident) is None:
            return None
        kind, inner = _need_kind(value)
        held = self.held_values(ident, prop)
        if kind == 'plain':
            return self.plain_verdict(ident, prop, inner, held, words)
        if kind == 'without':
            tokens = _value_tokens(inner)
            if not tokens:
                return None
            return not (self.clause_value(ident, prop, inner) is True or (not held and all((t in words for t in tokens))))
        if kind in ('floor', 'ceil'):
            return self.bound_verdict(held, inner, kind)
        return None

    def plain_verdict(self, ident, prop, inner, held, words):
        ways = [w.strip() for w in re.split('\\s+or\\s+|\\s*[/,;|]\\s*', inner) if w.strip()]
        if not ways:
            return None
        if any((self.clause_value(ident, prop, w) is True for w in ways)):
            return True
        said = any((bool(_value_tokens(w)) and all((t in words for t in _value_tokens(w))) for w in ways))
        if not held:
            return True if said else None
        return None if said else False

    def bound_verdict(self, held, inner, kind):
        want = _first_figure(inner)
        figures = [f for f in (_first_figure(v) for v in held if not re.search(SPAN_FIGURES, v)) if f]
        if not want or not figures:
            return None
        strict = bool(re.search(STRICT_WORDS, inner, re.I))
        fits = []
        for amount, unit in figures:
            if unit and want[1] and (unit.rstrip('s') != want[1].rstrip('s')):
                return None
            if kind == 'floor':
                fits.append(amount > want[0] if strict else amount >= want[0] - 1e-09)
            else:
                fits.append(amount < want[0] if strict else amount <= want[0] + 1e-09)
        return any(fits)

    def pool_state(self, ident: str, number: int) -> tuple[list[str], list[str]]:
        words = self.listing_words(ident)
        failing, unproven = ([], [])
        for owner, need in self.needs_now():
            if owner != number:
                continue
            verdict = self.need_verdict(ident, need, words)
            if verdict is False:
                failing.append(need)
            elif verdict is None:
                unproven.append(need)
        return (failing, unproven)

    def pick_pool(self, number: int) -> list[str]:
        item = self.items[number - 1]
        each = self.brief.get('budget_scope') == 'each'
        capped = isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool))
        cap = self.price_cap(number)
        lines = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0 and self.item_number(i) == number]
        base = self.named_ids(number) or (list(self.seen_order) if len(self.items) == 1 else [])
        pool = []
        for ident in dict.fromkeys(lines + base):
            price = self.price_of(ident)
            if price is None or (not self.buyable(ident)):
                continue
            if capped and price * (1 if each else item.qty) > self.budget + 1e-09:
                continue
            if cap is not None and price > cap + 1e-09:
                continue
            pool.append(ident)
        return pool

    def measure_of(self, ident: str, measure: str) -> float | None:
        row = {k: v for k, v in (self.rows.get(ident) or {}).items() if isinstance(v, (int, float, str)) and (not isinstance(v, bool))}
        for key, value in {**row, **(_sxfact_block(self.viewed(ident) or {}) or {})}.items():
            if _names(_spelled(measure), _spelled(key)):
                found = _first_figure(value)
                if found:
                    return found[0]
        return None

    def pick_order(self, ids: list[str]) -> list[str]:
        rule, measure = (self.brief.get('pick'), str(self.brief.get('pick_measure') or '').strip())
        if rule in ('most', 'least') and measure:
            sign = -1.0 if rule == 'most' else 1.0
            return sorted(ids, key=lambda i: (self.measure_of(i, measure) is None, sign * (self.measure_of(i, measure) or 0.0), self.price_rank(i), i))
        return sorted(ids, key=lambda i: (self.price_rank(i), i))

    def outranks(self, new: str, old: str) -> bool:
        rule, measure = (self.brief.get('pick'), str(self.brief.get('pick_measure') or '').strip())
        if rule in ('most', 'least') and measure:
            a, b = (self.measure_of(new, measure), self.measure_of(old, measure))
            if a is None or (b is not None and a == b):
                return a is not None and self.price_rank(new) < self.price_rank(old) - 1e-09
            return b is None or (a > b if rule == 'most' else a < b)
        return rule == 'cheapest' and self.price_rank(new) < self.price_rank(old) - 1e-09

    @_soft(None)
    def judged_fit(self, ident: str, number: int, spent: list[int]) -> bool | None:
        sx_others = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0 and self.item_number(i) != number]
        ids = [ident] + sx_others
        if len(self.items) > 1 and len(ids) < len(self.items):
            return None
        key = self.check_key(ids)
        if key not in self.pick_cache:
            if spent[0] >= PICK_JUDGES or ident not in self.full or (not self.judges(self.limits.spend_hard)):
                return None
            spent[0] += 1
            self.check_cart(ids, self.limits.spend_hard)
            self.pick_cache[key] = self.verdicts.get(key)
        return self.pick_cache[key]

    def choose_winner(self, number: int, keep: int, opens: list[int], spent: list[int]) -> dict[str, Any]:
        lines = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0 and self.item_number(i) == number]
        line = lines[0] if len(lines) == 1 else None
        order = self.pick_order(self.pick_pool(number))
        rule = self.brief.get('pick')
        needs = [need for owner, need in self.needs_now() if owner == number]
        line_bad = bool(line) and (line not in order or bool(self.pool_state(line, number)[0]))
        # With no stated needs yet, do not invent a cart line from search rank
        # (near-miss rows are often listed first). Keep an existing good line only.
        if not needs:
            return {'winner': line if line in order and (not line_bad) else None, 'line': line, 'line_bad': line_bad, 'line_verdict': None, 'order': order[:6]}
        pending = [i for i in order if i not in self.full and i != line]
        if line in order and (not line_bad):
            pending = [i for i in pending if order.index(i) < order.index(line)] if rule in RANKED else []
        room = PICK_OPENS - opens[0]
        if pending and room > 0 and self.left() > keep + min(room, len(pending)) and (not self.rushed()):
            ids = pending[:room]
            opens[0] += len(ids)
            self.open_fact_pages(ids, keep)
            self.trace.append({'kind': 'final_pick', 'step': 'open', 'item': number, 'ids': ids})
        states = {i: self.pool_state(i, number) for i in order}
        # Keep only rows with no failed need and no still-open need (silence after
        # detail is not enough to win; a soft judge must not waive verification).
        winner = line if line in order and (not line_bad) and (not states.get(line, ([], []))[1]) and rule not in RANKED else None
        for ident in order if winner is None else []:
            failing, unproven = states[ident]
            if failing or unproven:
                continue
            winner = ident
            break
        verdict = self.judged_fit(line, number, spent) if line_bad and winner is None else None
        return {'winner': winner, 'line': line, 'line_bad': line_bad, 'line_verdict': verdict, 'order': order[:6]}

    @_soft('')
    @_part
    def pick_round(self, forced: bool=False) -> str:
        stamp = self.pick_stamp()
        if self.finished or self.pick_rounds >= PICK_ROUNDS or (not self.roles.get('cart')) or stamp == self.pick_mark:
            return ''
        if self.left() <= self.tail() + 1 or self.broke:
            return ''
        self.pick_mark = stamp
        self.pick_rounds += 1
        linked = {n for pair in self.bound for n in pair}
        keep = self.tail() + 1 + len(self.items)
        opens, spent = ([0], [0])
        swaps: dict[str, tuple[str | None, int, str]] = {}
        self.pick_flagged = []
        report = {}
        for number in range(1, len(self.items) + 1):
            if number in linked:
                continue
            got = self.choose_winner(number, keep, opens, spent)
            report[number] = {k: got[k] for k in ('winner', 'line', 'line_bad', 'line_verdict')}
            winner, line = (got['winner'], got['line'])
            if winner and winner != line and (line is None or got['line_bad'] or self.outranks(winner, line)):
                why = 'its record states a different value than a requirement' if got['line_bad'] else 'it ranks ahead under the pick rule and its record meets every requirement'
                swaps[winner] = (line, number, why)
            elif not winner and got['line_bad'] and got['line_verdict'] is False:
                self.pick_flagged.append(number)
        self.trace.append({'kind': 'final_pick', 'step': 'round', 'forced': forced, 'report': report, 'flagged': self.pick_flagged})
        return self.apply_swaps(swaps, keep) or '' if swaps else ''

    @_soft(None)
    def apply_swaps(self, swaps: dict[str, tuple[str | None, int, str]], keep: int, head: str="Aura's final pick pass changed the cart") -> str | None:
        cart = self.roles.get('cart')
        unassigned = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0 and (not self.item_number(i))]
        if not swaps:
            return ''
        if not cart or (unassigned and any((old is None for old, _, _ in swaps.values()))):
            return None
        gone = [old for old, _, _ in swaps.values() if old]
        lines = {i: self.sx_held_units(i) or 1 for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0 and i not in gone}
        for new, (_, number, _) in swaps.items():
            lines[new] = self.items[number - 1].qty
        calls = self.sx_cart_calls(lines, gone)
        if not calls or len(calls) + keep > self.left():
            self.trace.append({'kind': 'final_pick', 'step': 'swap_skipped', 'lines': lines})
            return None
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            reply = None if faults else self.act(cart, args)
            if reply is None or self.finished:
                return None
            self.sx_note_cart(cart, args, reply.get('observation'))
            self.observe(cart, reply.get('observation'))
        self.dropped.update(gone)
        self.dropped.difference_update(swaps)
        self.built = [i for i in self.cart_ids() if not self.sold_out(i) and i not in self.dropped]
        self.trace.append({'kind': 'final_pick', 'step': 'swapped', 'swaps': {new: [old, why] for new, (old, _, why) in swaps.items()}})
        moved = '; '.join((f"{old or 'nothing'} -> {new} ({why})" for new, (old, _, why) in swaps.items()))
        return f'{head}: {moved}. Cart now: {self.cart_text()}. Check out with a call on its own.'

    def short_items(self) -> list[int]:
        out = []
        linked = {n for pair in self.bound for n in pair}
        for number in range(1, len(self.items) + 1):
            ids = self.pick_pool(number)
            if number not in linked and (not ids or all((self.pool_state(i, number)[0] for i in ids))):
                out.append(number)
        return out

    @_part
    def broaden_once(self, number: int) -> list[str]:
        plan = self.value_template()
        item = self.items[number - 1]
        phrase = (item.name or item.shelf).strip()
        if not plan or not phrase or (not self.can_search_on()) or (self.left() <= self.closing_keep() + 3):
            return []
        tool, base, field = plan
        faults: list[str] = []
        args = _shape({**base, field: phrase}, self.schemas.get(tool), 'args', faults)
        before = set(self.rows)
        reply = None if faults else self.see(tool, args, False, True)
        if reply is None:
            return []
        if self.gather_records(reply.get('observation')):
            self.searched = (self.searched + [dict(args)])[-8:]
        fresh = [i for i in self.rows if i not in before and self.buyable(i) and (self.item_number(i) in (number, 0))]
        fresh.sort(key=self.price_rank)
        read = [i for i in fresh if i not in self.full][:PICK_OPENS]
        if read and self.left() > self.closing_keep() + len(read) + 1:
            self.open_fact_pages(read, self.closing_keep() + 1)
        self.trace.append({'kind': 'no_match_guard', 'stage': 'broaden', 'item': number, 'phrase': phrase, 'fresh': fresh[:8], 'read': read})
        return fresh

    def near_miss(self, number: int) -> tuple[str, str] | None:
        best = None
        for ident in self.pick_pool(number):
            failing, _ = self.pool_state(ident, number)
            if len(failing) == 1 and (best is None or self.price_rank(ident) < self.price_rank(best[0])):
                best = (ident, failing[0])
        return best

    def open_property(self, number: int) -> tuple[str, list[str]] | None:
        item = self.items[number - 1]
        taken = item.musts + item.told
        for label, key, carried, values in self.sx_key_table():
            if len(self.items) > 1 and self.owner_of(label) != number:
                continue
            if re.search(ASK_AVOID, key, re.I) or re.search(NOT_PROPERTY, key, re.I) or re.search(CATCH_ALL, key, re.I):
                continue
            if any((_names(_spelled(key), _spelled(m.split(':', 1)[0])) for m in taken)) or any((_same_property(key, p) for p in item.free)):
                continue
            if self.told_about(number, key) or len(values) < 2:
                continue
            return (key, values[:2])
        return None

    @_part
    def put_question(self, number: int, label: str, text: str, samples: bool) -> list[str]:
        floor = self.closing_keep() + 1
        if self.finished or self.msgs_free() <= 0 or self.left() <= floor + 1 or (not self.sx_message_args(text)):
            return []
        batch = self.send([(number, text, text)], floor)
        told: list[str] = []
        if batch:
            self.finish_ask(number, [label], samples, batch, told)
            if told:
                self.version += 1
        return told

    def ask_in_guard(self, number: int) -> str:
        item = self.items[number - 1]
        near = self.near_miss(number)
        if near:
            prop, _, value = near[1].partition(':')
            label = prop.strip()
            text = f'For the {self.item_said(number)}, would a {label} other than {value.strip()} be acceptable?'
            told = self.put_question(number, label, text, False)
        else:
            found = self.open_property(number)
            if not found:
                return ''
            label = found[0]
            told = self.put_question(number, label, self.question(number, label, found[1]), True)
        self.trace.append({'kind': 'no_match_guard', 'stage': 'ask', 'item': number, 'near': near, 'told': told})
        if not told:
            return ''
        return f'Aura asked the shopper about the {item.name}; new or changed requirements: ' + '; '.join(told) + '. Check the listings already seen against them, search again where needed, and buy what fits.'

    @_soft('')
    @_part
    def shortfall_guard(self, forced: bool=False) -> str:
        if self.finished or self.guard_calls >= 4 or self.left() <= self.closing_keep() + 1:
            return ''
        short = self.short_items()
        if not short:
            return ''
        self.guard_calls += 1
        number = short[0]
        if number not in self.guard_broadened:
            self.guard_broadened.add(number)
            fresh = self.broaden_once(number)
            if fresh and number not in self.short_items():
                shown = ', '.join((self.priced(i) for i in fresh[:5]))
                return f'Aura searched the item {self.items[number - 1].name} by its name alone and read some of what came up ({shown}). Check them against every requirement and buy a fitting one; end without a purchase only if each fails.'
        if not self.guard_asked and self.roles.get('ask') and (self.msgs_free() > 0):
            self.guard_asked = True
            said = self.ask_in_guard(number)
            if said:
                return said
        self.trace.append({'kind': 'no_match_guard', 'stage': 'decline', 'items': short, 'forced': forced})
        return ''

    @_soft('')
    @_part
    def decline_rescue(self, forced: bool=False) -> str:
        stamp = self.pick_stamp()
        if self.finished or self.rescue_tries >= 3 or (not self.roles.get('cart')) or stamp == self.rescue_mark:
            return ''
        if self.left() <= self.tail() + 1 or self.bound:
            return ''
        self.rescue_mark = stamp
        self.rescue_tries += 1
        keep = self.tail() + 1 + len(self.items)
        opens, spent = ([0], [0])
        swaps: dict[str, tuple[str | None, int, str]] = {}
        for number in range(1, len(self.items) + 1):
            got = self.choose_winner(number, keep, opens, spent)
            if not got['winner']:
                self.trace.append({'kind': 'decline_rescue', 'stage': 'seen', 'found': False, 'item': number})
                return ''
            if got['winner'] != got['line']:
                swaps[got['winner']] = (got['line'], number, 'an acceptable listing was already seen')
        done = self.apply_swaps(swaps, keep, 'Aura read the listings already seen once more before any ending without a purchase and changed the cart')
        if done is None:
            return ''
        self.trace.append({'kind': 'decline_rescue', 'stage': 'seen', 'found': True, 'swaps': sorted(swaps), 'forced': forced})
        return done or f'Aura checked the listings already seen: the cart holds a fit for every item ({self.cart_text()}). Check out with a call on its own; end without buying only if a record clearly breaks a requirement.'

    @_soft('')
    def reserved_ask(self) -> str:
        if self.rescue_asked or (not self.roles.get('ask')) or self.finished or (self.msg_limit - self.msg_used < 2) or (self.msgs_free() < 2):
            return ''
        number = (self.unheld_items() or [1])[0]
        found = self.open_property(number)
        if not found:
            return ''
        self.rescue_asked = True
        told = self.put_question(number, found[0], self.question(number, found[0], found[1]), True)
        self.trace.append({'kind': 'decline_rescue', 'stage': 'ask', 'item': number, 'label': found[0], 'told': told})
        if not told:
            return ''
        return 'Aura asked the shopper one more question before ending; new requirements: ' + '; '.join(told) + '. Apply them to the listings already seen and search again where needed.'

    def refuse_turn(self) -> str:
        return self.decline_rescue() or self.shortfall_guard() or self.reserved_ask()

    def rescue_before_decline(self) -> bool:
        for attempt in range(2):
            if self.finished:
                return False
            if self.decline_rescue(True):
                return not self.finished
            if attempt or not (self.shortfall_guard(True) or self.reserved_ask()):
                break
        return False

    @_soft('')
    def end_for_mismatch(self) -> str:
        refuse = self.roles.get('refuse')
        if self.finished or (not refuse) or (not self.pick_flagged) or (not self.can_refuse()) or self.left() < 2:
            return ''
        self.trace.append({'kind': 'no_match_guard', 'stage': 'end', 'flagged': self.pick_flagged})
        self.decline_force(refuse)
        return 'Aura ended without a purchase: a cart line contradicts a requirement and no listing seen meets everything.' + (' [episode finished]' if self.finished else '')

class Loom(Runtime, Request, Catalog, Search, Interview, Chains, Follow, Cart, Ending, PickDesk):

    def _state(self) -> None:
        self._boot_loom = 0
        self.recent: list[str] = []
        self.chat: list[dict[str, Any]] = []
        self.read_cache: dict[str, tuple[int, int, str]] = {}
        self.turn_carted = False

    def listed(self) -> list[dict[str, Any]]:
        ask = self.roles.get('ask')
        return [t for t in self.tools if t['function']['name'] != ask or self.sx_message_args('x' * 200) is None]

    def offered(self) -> list[dict[str, Any]]:
        left = self.left()
        ends, keep = self.sx_tools_kept(left)
        tools = self.listed()
        if keep is not None and ends:
            narrowed = [t for t in tools if t['function']['name'] in keep]
            tools = narrowed or tools
        return tools

    def sx_tools_kept(self, left):
        keep: set[str] | None = None
        ends = {self.roles.get('buy'), self.roles.get('refuse')} - {None}
        if left <= self.tail():
            keep = set(ends)
        elif left <= self.tail() + 3:
            keep = set(ends) | {self.roles.get('cart'), self.roles.get('cart_view')}
        elif left <= len(self.items) + 5 and self.buys == 0 and (not self.chain_waits()):
            keep = set(ends) | {self.roles.get('cart'), self.roles.get('cart_view'), self.roles.get('offer')}
            if self.roles.get('offer') and self.facts_tool():
                keep.add(self.facts_tool())
        return (ends, keep)

    def context(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        tail = self.sx_status()
        self.tail_size = len(tail)
        last = self.chat[-1] if self.chat else {}
        if self.limits.status_kept and last.get('role') == 'tool' and isinstance(last.get('content'), str):
            if self.status_at != len(self.chat):
                last['content'] += '\n' + tail
                self.status_at = len(self.chat)
            self.tail_size = 0
            return (self.chat, self.listed())
        return (self.chat + [{'role': 'user', 'content': tail}], self.listed())

    def sx_join_opens(self, calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        opener, joiner, target = (self.roles.get('open'), self.roles.get('compare'), self.sx_single_target(self.roles.get('open')))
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
        return self.sx_joined_calls(picks, calls, joiner, many)

    def sx_joined_calls(self, picks, calls, joiner, many):
        first = picks[0][0]
        out = []
        for index, call in enumerate(calls):
            if index == first:
                out.append({'id': call['id'], 'type': 'function', 'function': {'name': joiner, 'arguments': _dump({many: [i for _, i in picks]})}})
            elif index in {i for i, _ in picks}:
                out.append({'id': call['id'], 'joined': True})
            else:
                out.append(call)
        self.trace.append({'kind': 'joined', 'ids': [i for _, i in picks]})
        return out

    def views_ahead(self, calls: list[dict[str, Any]], index: int, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        views = {self.roles.get('open'), self.roles.get('offer'), self.facts_tool()} - {None}
        actions = [{'name': name, 'args': args}]
        if name not in views or not self.sx_single_target(name):
            return actions
        marks = {name + _dump(args)}
        for call in calls[index + 1:]:
            fn = call.get('function') or {}
            tool = fn.get('name')
            key = self.sx_single_target(tool) if tool in views else None
            raw = fn.get('arguments')
            more = raw if isinstance(raw, dict) else _json_obj(raw) if isinstance(raw, str) and raw.strip() else None
            if not key or not isinstance(more, dict) or len(actions) >= self.limits.group_steps:
                break
            faults: list[str] = []
            more = _shape(more, self.schemas[tool], 'args', faults)
            if faults:
                break
            more, wrong = self.sx_resolve_ids(tool, more)
            if wrong or set(more) != {key}:
                break
            more = self.row_ids(tool, more)
            ident = str(more.get(key))
            mark = tool + _dump(more)
            cached = self.read_cache.get(mark)
            if ident not in self.rows or ident in self.gone or mark in marks or (mark in self.recent) or (cached and cached[0] == self.version):
                break
            if self.viewed_before(tool, ident) or (tool, ident) in self.factless:
                break
            if not self.env.as_if(len(actions), lambda: tool in {t['function']['name'] for t in self.offered()} and self.left() > self.tail()):
                break
            marks.add(mark)
            actions.append({'name': tool, 'args': more})
        return actions

    def sx_cart_moves(self, cart: str, args: dict[str, Any]) -> list[tuple[str, bool]]:
        spec = (self.schemas.get(cart) or {}).get('properties') or {}
        off = any((isinstance((spec.get(k) or {}).get('enum'), list) and v in spec[k]['enum'][1:] for k, v in args.items()))
        out: list[tuple[str, bool]] = []

        def walk(node: Any, off: bool) -> None:
            if isinstance(node, dict):
                counts = [_count(v) for v in node.values() if not isinstance(v, (str, dict, list))]
                here = off or any((c is not None and c <= 0 for c in counts))
                for value in node.values():
                    if isinstance(value, str) and value.strip() in self.rows:
                        out.append((value.strip(), here))
                    elif isinstance(value, (dict, list)):
                        walk(value, here)
            elif isinstance(node, list):
                for value in node:
                    if isinstance(value, str) and value.strip() in self.rows:
                        out.append((value.strip(), off))
                    else:
                        walk(value, off)
        walk(args, off)
        return out

    def same_item(self, old: str, new: str) -> int:
        cat_key = self.sx_category_key()
        if not cat_key:
            return 1 if len(self.items) == 1 else 0
        kind = self.row_kind(old, cat_key)
        if not kind or kind != self.row_kind(new, cat_key):
            return 0
        return self.owner_of(str((self.rows.get(old) or {}).get(cat_key) or '')) or (1 if len(self.items) == 1 else 0)

    def sx_same_stated(self, old: str, new: str, number: int) -> str:
        shown = []
        for prop in dict.fromkeys((need.partition(':')[0].strip() for owner, need in self.needs_now() if owner == number and self.sx_price_limit(need) is None)):
            sx_spelled = _spelled(prop)
            if not sx_spelled:
                continue
            held = [[str(v).strip() for k, v in (_sxfact_block(self.full.get(i) or {}) or {}).items() if _names(sx_spelled, _spelled(str(k))) and isinstance(v, (str, int, float)) and str(v).strip()] for i in (old, new)]
            a, b = held
            if not a and (not b):
                continue
            if not a or not b:
                return ''
            amounts, words = self.same_values(a, b)
            if not (words or amounts):
                return ''
            shown.append(f'{prop}: "{a[0][:40]}" / "{b[0][:40]}"')
        return '; '.join(shown)

    def same_values(self, a, b):
        words = set().union(*map(_note_words, a)) == set().union(*map(_note_words, b))
        ours, theirs = (_sxamounts(' '.join(a)), _sxamounts(' '.join(b)))
        amounts = bool(ours) and len(ours) == len(theirs) and all((_sxsame_amount(x, y) for x, y in zip(ours, theirs)))
        return (amounts, words)

    def sx_swap_links(self, old: str, new: str, moves: list[tuple[str, str, bool]], now: list[str]) -> str:
        if not self.bound:
            return ''
        kept, moved = self.swap_states(moves, now, new, old)
        if moved == kept:
            return ''
        return '; '.join((f'{p} with {m}: {kept[p, m]} -> {moved[p, m]}' for p, m in moved if moved[p, m] != kept[p, m]))

    def swap_states(self, moves, now, new, old):

        if 0:

            pass
        removed = {i for _, i, off in moves if off}
        added = [i for _, i, off in moves if not off]
        after = list(dict.fromkeys([i for i in now if i not in removed] + added))
        held = list(dict.fromkeys([i for i in after if i != new] + [old]))
        moved, kept = (self.link_state(after), self.link_state(held))
        return (kept, moved)

    @_soft(dict)
    def sx_notation_swap(self, calls: list[dict[str, Any]]) -> dict[str, str]:
        cart = self.roles.get('cart')
        if not cart or self.brief.get('pick') in ('most', 'least'):
            return {}
        verdict = self.verdicts.get(self.check_key(self.cart_ids()))
        now = [i for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0 and (not self.sold_out(i))]
        if not now or verdict is False:
            return {}
        moves = self.reply_moves(calls, cart)
        out: dict[str, str] = {}
        for cid, new, off in moves:
            if off or new in now or new not in self.full or (cid in out):
                continue
            self.refuse_swap(now, new, verdict, moves, out, cid)
        return out

    def reply_moves(self, calls, cart):
        moves: list[tuple[str, str, bool]] = []
        for call in calls:
            fn = call.get('function') or {}
            raw = fn.get('arguments')
            args = raw if isinstance(raw, dict) else _json_obj(raw) if isinstance(raw, str) and raw.strip() else None
            if fn.get('name') == cart and isinstance(args, dict):
                moves += [(call['id'], i, off) for i, off in self.sx_cart_moves(cart, args)]
        return moves

    def refuse_swap(self, now, new, verdict, moves, out, cid):
        for old in now:
            number = self.same_item(old, new)
            dear, cheap = (self.price_of(new), self.price_of(old))
            if not number or dear is None or cheap is None or (dear <= cheap + 1e-09) or (not (verdict or self.clause_needs(old, number))):
                continue
            same = self.sx_same_stated(old, new, number)
            if not same:
                continue
            links = self.sx_swap_links(old, new, moves, now)
            if links:
                self.trace.append({'kind': 'notation_swap_links', 'keep': old, 'add': new, 'links': links})
                break
            out[cid] = f'Not run (no step used): {old} in the cart already meets the requirements, and {new} states the same values in other wording ({same}) at a higher price ({dear:g} against {cheap:g}). Spelling, notation and small words such as "the" do not make a value different, so keep {old}.'
            out.update({c: f'Not run (no step used): {old} stays in the cart; it meets the requirements and {new} differs from it only in wording ({same}).' for c, i, o in moves if o and i == old and (c != cid)})
            self.trace.append({'kind': 'notation_swap', 'keep': old, 'add': new, 'same': same[:200], 'checked': bool(verdict)})
            break

    @_soft('')
    def sx_late_fit(self, anytime: bool=False) -> str:
        left = self.left()
        if left > self.limits.hold_steps and (not anytime) or left < 2 or self.brief.get('pick') != 'cheapest':
            return ''
        cart = [i for i in self.cart_ids() if not self.sold_out(i)]
        shown: list[str] = []
        named: dict[str, list[str]] = {}
        sure: dict[str, str] = {}
        for line in cart:
            number = self.item_number(line)
            price = self.price_of(line)
            if not number or price is None:
                continue
            pool = self.late_cheaper_fits(number, cart, price, line)
            if not pool:
                continue
            named[line] = pool
            checked = self.check_swaps(pool, cart, line, sure)
            sx_record = lambda i: f'{i} at {self.price_of(i):g}: ' + _dump(_clip(self.full.get(i) or self.rows.get(i), 160))[:900]
            if line in sure:
                shown.append(f'- {sure[line]} in place of {line} at {price:g} ({self.items[number - 1].name}): an independent check of the cart with it says it meets every requirement now in force. ' + sx_record(sure[line]))
            elif not checked:
                shown.append(f'- instead of {line} at {price:g} ({self.items[number - 1].name}), to judge: ' + ' | '.join((sx_record(i) for i in pool)))
        self.trace.append({'kind': 'late_fit', 'left': left, 'named': named, 'sure': sure})
        return self.late_note(sure, cart, shown, left)

    def late_cheaper_fits(self, number, cart, price, line):
        pool = [i for i in self.named_ids(number) if i in self.full and i not in cart and self.buyable(i) and (self.price_of(i) is not None) and ((self.price_of(i) or 0.0) < price - 1e-09)]
        pool = [i for i in pool if self.unstated_need(i, number) is None and self.phrase_fit(i, number) is not False]
        if self.bound:
            pool = [i for i in pool if not self.fit_faults([c for c in cart if c != line] + [i])]
        pool = sorted(pool, key=lambda i: self.price_of(i) or 0.0)[:3]
        return pool

    def check_swaps(self, pool, cart, line, sure):

        if 0:

            pass
        checked = False
        for ident in pool[:self.limits.late_checks]:
            if self.rushed() or not self.judges(self.limits.spend_hard) or self.no_credit:
                break
            ids = [c for c in cart if c != line] + [ident]
            self.check_cart(ids, self.limits.spend_hard)
            verdict = self.verdicts.get(self.check_key(ids))
            checked = checked or verdict is not None
            if verdict:
                sure[line] = ident
                break
        return checked

    def late_note(self, sure, cart, shown, left):
        if len(sure) == 1:
            acted = self.sx_late_swap(cart, sure)
            if acted:
                return acted
        if not shown:
            return ''
        return f'\n[Aura] The requirements changed at the checkout and {left} steps are left. Cheaper listings already read for the cart lines:\n' + '\n'.join(shown) + '\nPut the checked listing (or, unchecked, the cheapest one that meets every requirement in force) in place of that line (one cart call when the cart tool replaces the line), then check out; otherwise check out as it is.'

    def sx_late_swap(self, cart: list[str], sure: dict[str, str]) -> str:
        cart_tool, buy = (self.roles.get('cart'), self.roles.get('buy'))
        if not cart_tool or not buy or self.finished:
            return ''
        (line, ident), = sure.items()
        number = self.item_number(line)
        units = self.cart_lines.get(line) or (self.items[number - 1].qty if number else 1)
        lines = {i: self.cart_lines.get(i, 1) for i in cart if i != line}
        lines[ident] = units
        if not self.verdicts.get(self.check_key(list(lines))) or self.plan_holds(lines):
            return ''
        calls = self.sx_cart_calls(lines, [line])
        if not calls or len(calls) + 1 > self.left():
            return ''
        done = []
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart_tool), 'args', faults)
            if faults:
                return ''
            reply = self.act(cart_tool, args)
            if reply is None or self.finished:
                return ''
            self.sx_note_cart(cart_tool, args, reply.get('observation'))
            self.observe(cart_tool, reply.get('observation'))
            done.append(_dump(args))
        return self.sx_swap_checkout(buy, line, ident, calls, done)

    def sx_swap_checkout(self, buy, line, ident, calls, done):
        faults = []
        args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
        go, said = self.gate('order') if not faults else (False, '')
        self.trace.append({'kind': 'late_swap', 'line': line, 'with': ident, 'calls': len(calls), 'go': go})
        if not go or self.left() < 1:
            return '\n[Aura] The requirements changed at the checkout: Aura put ' + ident + ' in place of ' + line + ' (an independent check of the cart with it says it meets every requirement now in force; ' + '; '.join(done) + '). ' + (said + ' ' if said else '') + 'Check out now.'
        reply = self.act(buy, args)
        if reply is None:
            return ''
        self.buys += 1
        if not reply.get('finished'):
            self.refused_at = self.step
        self.observe(buy, reply.get('observation'))
        return '\n[Aura] The requirements changed at the checkout: Aura put ' + ident + ' in place of ' + line + ' (an independent check of the cart with it says it meets every requirement now in force; ' + '; '.join(done) + ') and checked out. Store reply: ' + self.show(reply.get('observation'))

    @_part
    def run_calls(self, calls: list[dict[str, Any]]) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        self.turn_carted = False
        calls = self.sx_join_opens(calls)
        kept = self.sx_notation_swap(calls)
        for index, call in enumerate(calls):
            reply = self.call_reply(calls, index, call, kept)
            out.append((call['id'], reply))
        if self.turn_carted and out and (not self.finished):
            more = self.after_cart()
            if more:
                out[-1] = (out[-1][0], out[-1][1] + more)
        return out

    def after_cart(self) -> str:

        if 0:

            pass
        had = set(self.walked)
        below = self.first_lines()
        more = '\n[Aura] ' + below if below else ''
        self.change_seen(had)
        if not self.finished and (not self.env.kept):
            more += self.change_walk()
        return more

    def call_reply(self, calls: list[dict[str, Any]], index: int, call: dict[str, Any], kept: dict[str, str]) -> str:
        allowed = {t['function']['name'] for t in self.offered()}
        cid = call['id']
        if call.get('joined'):
            return 'Shown in the side-by-side result above: Aura opened these listings together in one step.'
        fn = call.get('function') or {}
        name = fn.get('name')
        raw = fn.get('arguments')
        if self.finished:
            return 'Not run: the episode is over.'
        if cid in kept:
            return kept[cid]
        if name == self.roles.get('ask') and self.sx_message_args('x' * 200) is not None:
            return "Not run (no step used): Aura's interviewer handles every message to the shopper."
        if name not in self.schemas:
            return f"Not run (no step used): unknown tool. Tools: {', '.join(sorted(allowed))}."
        if name not in allowed:
            return 'Not run (no step used): too few steps are left for that; use: ' + ', '.join(sorted(allowed)) + '.'
        if isinstance(raw, dict):
            args = raw
        else:
            args = _json_obj(raw) if (raw or '').strip() else {}
            if args is None:
                return 'Not run (no step used): the arguments were not one JSON object.'
        faults: list[str] = []
        asked = args
        args = _shape(args, self.schemas[name], 'args', faults)
        if faults:
            return 'Not run (no step used): ' + '; '.join(faults[:6])
        args, wrong = self.sx_resolve_ids(name, args)
        if wrong:
            return 'Not run (no step used): ' + wrong + '.'
        if name == self.roles.get('ask'):
            barred = self.forbids_message(max(_strings(args), key=len, default=''))
            if barred:
                self.trace.append({'kind': 'forbidden_message', 'where': 'loop', 'step': barred})
                return f'Not run (no step used): the request says not to do this ({barred}). Place the order without asking the shopper to approve it.'
        if name == self.roles.get('cart'):
            args = self.sx_whole_removal(name, args)
        trimmed = self.cut_note(name, asked, args)
        many = self.compare_target() if name == self.roles.get('compare') else None
        if many and isinstance(args.get(many), list) and (len(args[many]) > self.compare_room()) and self.compare_bad:
            room = self.compare_room()
            trimmed = f"\n[Aura] Sent the first {room} listings only: this store shows at most {room} side by side. Not shown yet: {', '.join(map(str, args[many][room:]))}."
            args = {**args, many: args[many][:room]}
        target = self.sx_single_target(name)
        if target and name in (self.roles.get('open'), self.roles.get('offer')) and (str(args.get(target)) in self.gone):
            return f'Not run (no step used): {args[target]} sold out at step {self.gone[str(args[target])]} and will not come back. Replace its cart line with another fitting listing.'
        if name == self.roles.get('cart') and any(((_count(v) or 0) < 0 for v in args.values() if not isinstance(v, str))):
            view = _dump(self.cart_view) if self.cart_seen_at >= self.cart_at else ''
            absent = [v for v in args.values() if isinstance(v, str) and v in self.rows and (v not in self.cart_lines) and (v not in view) and (v not in self.cart_said)]
            if absent:
                return f'Not run (no step used): {absent[0]} is not in the cart, so there is nothing to take off. Cart now: ' + self.cart_text()
        ending = self.is_buy(name, args) or self.is_refuse(name, args)
        plain_jobs = {tool for job, tool in self.roles.items() if job != 'search'}
        if ending and len(calls) > 1:
            return 'Not run (no step used): send the finishing call on its own, after reading your other results.'
        if not ending and self.left() <= self.tail() and (self.roles.get('buy') or self.roles.get('refuse')):
            return "Not run (no step used): the last steps are kept for checking out (with the shopper's approval of the basket when it is due) or ending without a purchase."
        fresh = name not in plain_jobs and self.query_is_new(name, args)
        asked_for = args
        args = self.sx_first_look(name, args, fresh)
        if args != asked_for:
            trimmed += f'\n[Aura] This is a new search, so Aura asked for its first page ({_dump(asked_for)} was the call you sent).'
        args = self.row_ids(name, args)
        stripped = self.strip_dead(name, args) if name == self.roles.get('search') else None
        if stripped:
            args, trimmed = (stripped[0], trimmed + stripped[1])
        unsaid = self.sx_unsaid_hold(name, args) if name == self.roles.get('search') else ''
        if unsaid:
            return unsaid
        if name == self.roles.get('search') and self.codes_dead and self.names_code(args):
            return "Not run (no step used): this store's search found nothing for a model or part code. Search by words and values, list the category, and read the codes on the rows."
        mark = name + _dump(args)
        if not ending and name != self.roles.get('cart') and (mark in self.recent):
            return 'Not run (no step used): you just made this same call and nothing changed; its result is above.'
        readers = {self.roles.get(r) for r in ('search', 'open', 'offer', 'compare')} - {None}
        cached = self.read_cache.get(mark)
        if name in readers and cached and (cached[0] == self.version):
            return f'Not run (no step used): the same call at step {cached[1]} returned this, and nothing has changed since:\n' + cached[2][:3000]
        sx_known = self.sx_maker_misuse(name, args) or (self.known_result(name, args) if name not in plain_jobs and (name == self.roles.get('search') or self.shapes.get(name)) else '')
        if sx_known:
            if name == self.roles.get('search') and self.gather_records(self.cached_page(name, args)):
                self.searched = (self.searched + [dict(args)])[-8:]
            return sx_known + trimmed
        if target and name in readers and (name != self.roles.get('compare')) and (self.viewed_before(name, str(args.get(target))) or (name, str(args.get(target))) in self.factless):
            return f'Not run (no step used): {args[target]} has shown everything this view gives since the last change. Its record: ' + self.record_of(str(args[target]))
        if many and isinstance(args.get(many), list) and args[many]:
            keep = [i for i in args[many] if not self.viewed_before(name, str(i))]
            if not keep:
                return 'Not run (no step used): these listings have shown everything this view gives since the last change. Their records:\n' + '\n'.join((f'{i}: {self.record_of(str(i))}' for i in args[many]))[:4000]
            if len(keep) < len(args[many]):
                trimmed += f"\n[Aura] Left out {', '.join((str(i) for i in args[many] if i not in keep))}: shown in full already, nothing changed since."
                args = {**args, many: keep}
                mark = name + _dump(args)
        if ending and self.left() > self.limits.hold_steps:
            if self.is_buy(name, args):
                held = self.buy_guards()
                if held is not None:
                    return held
            elif self.left() > self.limits.refuse_trail_keep:
                held = self.refuse_guards()
                if held is not None:
                    return held
        late = self.late_review() if self.is_refuse(name, args) and self.left() <= self.limits.late_refuse_steps else ''
        if late:
            return 'Not run yet (no step used). ' + late
        if self.is_refuse(name, args) and self.left() <= self.limits.late_refuse_steps and (not self.late_held):
            lines = [i for i in self.built if not self.sold_out(i)]
            fresh = self.cart_view is not None and self.cart_seen_at >= self.cart_at
            missing = [i for i in lines if i not in self.cart_ids() or (i in self.dropped and (not fresh))]
            if len(lines) >= len(self.items) and len(missing) + 1 <= self.left() and (not self.faulty_cart(lines, missing)) and (not self.near_lines(lines, 'decline hold')):
                self.late_held = True
                self.trace.append({'kind': 'late_decline_held', 'lines': lines, 'missing': missing})
                redo = f"Put {', '.join(missing)} back in the cart at the requested quantities, then check out." if missing else 'Check out the cart as it is.'
                return 'Not run yet (no step used). Ending without a purchase earns nothing when the store has a fitting listing, and running short of steps does not show that it has none. ' + redo + ' End without a purchase only if your search showed that some requested item has no listing that meets its requirements; then send the ending call again.'
        # FORK:NO_MATCH
        if self.is_refuse(name, args) and (not self.leads) and (not self.pushed) and (self.left() > self.max_steps // self.limits.push_share) and self.can_search_on():
            self.pushed = True
            return f"Not run yet (no step used). {self.left()} steps are still left, so search in ways you have not tried before ending: browse each requested category and page using the token or offset the store returns, try single-word value queries and the property's other names, and open the listings that might fit. End without a purchase only after that."
        if self.is_refuse(name, args):
            turn = self.refuse_turn()
            if turn:
                return 'Not run yet. ' + turn + '\nCart now: ' + self.cart_text()
            done = self.fill_cart_lines()
            if done:
                return done + (' [episode finished]' if self.finished else '')
            args = self.sx_quiet(name, args)
        if self.is_buy(name, args):
            late = self.sx_late_question()
            if late:
                return 'Not run yet. ' + late + '\nCart now: ' + self.cart_text()
        if ending and self.left() >= self.limits.gate_steps:
            go, said = self.gate('order' if self.is_buy(name, args) else 'end')
            if not go:
                return 'Not run yet. ' + said + '\nCart now: ' + self.cart_text()
            if said:
                trimmed = '\n[Aura] ' + said + trimmed
        return self.carry_out(calls, index, name, args, mark, trimmed, ending, many, fresh, readers)

    def buy_guards(self) -> str | None:
        fit = self.fit_hold()
        if fit is not None:
            return fit
        final = self.pick_round()
        if final:
            return 'Not run yet. ' + final
        if self.pick_flagged:
            retry = self.shortfall_guard()
            if retry:
                return 'Not run yet. ' + retry + '\nCart now: ' + self.cart_text()
            ended = self.end_for_mismatch()
            if ended:
                return ended
        hunted = self.scan_cheaper()
        wider = self.sx_wider_hold()
        if wider:
            return wider + '\nCart now: ' + self.cart_text()
        reread = self.sx_reread_offers()
        self.sx_read_cart_facts()
        if self.note_sold:
            self.find_sold()
        if self.cart_touched and self.cart_seen_at < self.cart_at and self.roles.get('cart_view') and (self.left() > self.limits.cart_view_keep) and (not self.rushed()):
            faults = []
            view_args = _shape({}, self.schemas.get(self.roles['cart_view']), 'args', faults)
            view = self.act(self.roles['cart_view'], view_args) if not faults else None
            if view is not None:
                self.cart_view = view.get('observation')
                self.cart_seen_at = self.step
                change = self.observe(self.roles['cart_view'], self.cart_view)
                if change:
                    self.queued = []
                    return 'Not run yet (no step used). Looking at the cart showed a change: ' + change + '\nCart now: ' + self.cart_text() + '\nApply the change, fix the cart if needed, then check out.'
        swap = self.swap_hint()
        held = [i for i in self.cart_ids() if i in self.gone] if self.sold_holds < 2 else []
        if swap or held:
            self.sold_holds += 0 if swap else 1
            return 'Not run yet (no step used). ' + (swap or f"{', '.join(held)} in the cart is sold out: replace that line first.") + '\nCart now: ' + self.cart_text()
        again = self.refused_again()
        if again:
            return again
        chain, hold = self.trail(None, self.limits.last_turn)
        if hold:
            return 'Not run yet (no step used). ' + chain + '\nCart now: ' + self.cart_text()
        fit = self.fit_hold()
        if fit is not None:
            return fit
        faults = self.line_faults(True) if self.line_holds < 2 and self.left() > self.tail() + self.limits.line_hold_keep else []
        fixed = []
        if faults and all((' is held at ' in f for f in faults)):
            fixed = self.sx_fix_counts(self.count_fixes())
            faults = self.line_faults(True) if fixed else faults
            if fixed and (not faults):
                self.line_holds += 1
                return "Not run yet (no step used). Aura set the cart's quantities itself: " + '; '.join(fixed) + '. If the store refused any of these, fix those lines; then check out.\nCart now: ' + self.cart_text()
        if faults:
            self.line_holds += 1
            self.trace.append({'kind': 'line_hold', 'faults': faults[:6]})
            return 'Not run yet (no step used). The cart does not match the request yet: ' + '; '.join(faults[:6]) + ". Fix those lines (the cart tool's own way to add or take off units), then check out.\nCart now: " + self.cart_text()
        lines = self.cart_ids()
        read = self.open_fact_pages(lines, self.tail() + (1 if len(lines) >= 2 else self.limits.single_line_keep))
        self.expose_refs(lines, self.tail() + 1)
        read += self.cheaper_rows()
        ranked = self.rank_unstated()
        read += ranked[1:-1]
        near = self.near_guard()
        if near:
            seen = "Aura read these listings' attributes for this check (one step each):\n" + '\n'.join(read) + '\n' if read else ''
            return 'Not run yet. ' + chain + seen + near + '\nCart now: ' + self.cart_text()
        verdict = self.check_cart()
        below = self.below_cart(True)
        if verdict:
            seen = "Aura read these listings' attributes for the check (one step each):\n" + '\n'.join(read) + '\n' if read else ''
            seen = (hunted + ' ' + self.below_cart() + '\n' if hunted else '') + seen
            return 'Not run yet. ' + chain + seen + verdict + self.scan_at_checkout('check') + ('\n' + below if below else '') + '\nCart now: ' + self.cart_text()
        if below:
            return 'Not run yet. ' + chain + below + '\nCart now: ' + self.cart_text()
        if ranked:
            return 'Not run yet. ' + chain + '\n'.join(ranked) + '\nCart now: ' + self.cart_text()
        if reread and self.cost > self.limits.spend_soft:
            return "Not run yet (no step used). Aura re-read the cart's listings just now:\n" + reread + '\nCheck out again when every line still shows stock and a price inside the budget; otherwise replace that line first.'
        return None

    def fit_hold(self) -> str | None:
        misfit = self.fit_faults() if self.fit_holds < 2 and self.left() > self.tail() + self.limits.hold_keep else []
        if misfit:
            self.fit_holds += 1
            self.trace.append({'kind': 'fit_hold', 'faults': misfit[:4]})
            return 'Not run yet (no step used). A part in the cart does not work with the device in the cart: ' + '; '.join(misfit[:3]) + '. Swap the part (or the device), then check out.' + self.scan_at_checkout('misfit') + '\nCart now: ' + self.cart_text()
        return None

    def refuse_guards(self) -> str | None:
        pointed = self.refuse_chain_walk()
        if pointed:
            return 'Not run yet (no step used). ' + pointed
        saved = self.decline_rescue()
        if saved:
            return 'Not run yet (no step used). ' + saved
        again = self.fit_scanned
        self.rank_unfit()
        self.scan_fits()
        if (again or not self.fit_scanned) and (not self.leads):
            self.count_unread_pages(self.unheld_items() or list(range(1, len(self.items) + 1)), self.scan_read_room(), False)
        review = self.audit()
        if review:
            return 'Not run yet (no step used). ' + review
        if self.leads and self.left() > self.limits.refuse_block_keep and (self.refuse_blocks == 0):
            self.refuse_blocks = 1
            first = self.leads[0]
            self.check_cart([first], self.limits.spend_hard)
            if self.verdicts.get(self.check_key([first])) and first in self.leads:
                self.confirmed = first
                self.trace.append({'kind': 'refuse_blocked', 'confirmed': first})
                return f"Not run yet (no step used). An independent check of {first}'s records says it meets every requirement. Add it to the cart at the requested quantity and check out; end without a purchase only if its record clearly breaks a requirement."
        more = self.claim_note()
        if more:
            return 'Not run yet. ' + more
        shown = self.open_hits(self.unheld_items() or list(range(1, len(self.items) + 1)))
        if shown:
            return 'Not run yet. ' + shown
        held = self.decline_guard()
        if held:
            return 'Not run yet (no step used). ' + held
        return None

    def carry_out(self, calls: list[dict[str, Any]], index: int, name: str, args: dict[str, Any], mark: str, trimmed: str, ending: bool, many: str | None, fresh: bool, readers: set[str]) -> str:
        if not self.env.kept:
            self.env.sx_foresee(self.views_ahead(calls, index, name, args))
        reply = self.act(name, args)
        if reply is None:
            return 'The call failed (network or server). You may try again.'
        observation = reply.get('observation')
        if many and isinstance(args.get(many), list) and (len(args[many]) > 1):
            shown = _dump(observation)
            if not any((str(i) in shown for i in args[many])):
                self.compare_bad = min(self.compare_bad or 999, len(args[many]))
                trimmed += f'\n[Aura] The side-by-side view showed nothing for {len(args[many])} listings: send at most {self.compare_room()} per call.'
            else:
                self.compare_ok = max(self.compare_ok, len(args[many]))
        self.recent = (self.recent + [mark])[-3:]
        self.id_args.update(((name, k) for k, v in args.items() if (v if isinstance(v, list) else [v]) and all((isinstance(x, str) and x in self.rows for x in (v if isinstance(v, list) else [v])))))
        self.ingest_observation(observation)
        if name == self.roles.get('compare'):
            rows = self.gather_records(observation)
            if rows:
                self.facts_from[name] = self.facts_from.get(name, False) or any((_sxfact_block(r) for _, r in rows))
        if name in readers - {self.roles.get('search')}:
            self.log_view(name, observation)
        plain = {tool for job, tool in self.roles.items() if job != 'search'}
        if name not in plain and (not ending):
            self.judge_store(name, args, observation)
            self.tally_order(name, observation)
        paged = self.more_pages(name, args, observation) if name not in plain and (not ending) else ''
        if not paged and name not in plain and (not ending):
            paged = self.change_any(name, args, observation)
        paged += self.single_stated() if name not in plain and (not ending) else ''
        paged += self.last_page_first(name, args, observation) if fresh and (not ending) else ''
        paged += self.shorter_search(name, args, observation) if name not in plain and (not ending) else ''
        if self.sx_single_target(name) and name not in (self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse'), self.roles.get('ask')):
            listing = self.ident(observation) if isinstance(observation, dict) else None
            if listing:
                self.note_facts(name, bool(_sxfact_block(observation)))
                if name == self.roles.get('open') and self.facts_from.get(name) is False:
                    other = next((t for t in self.schemas if t != name and self.sx_single_target(t) and (self.facts_from.get(t) is not False) and (t not in (self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse'), self.roles.get('ask'), self.roles.get('search'))) and (not self.lists_things(t))), None)
                    if other:
                        self.roles['open'] = other
                if self.facts_from.get(name) is False and name != self.roles.get('open') and (not self.roles.get('offer')):
                    self.roles['offer'] = name
                if name == self.offer_tool():
                    self.offer_seen[listing] = self.step
        if name == self.roles.get('cart'):
            refused_cart = _cart_refused(observation)
            self.sx_note_cart(name, args, observation)
            self.cart_said = _dump(observation)
            self.recent = []
            counts = [_count(v) for v in args.values() if not isinstance(v, str) and _count(v) is not None]
            for value in args.values():
                if counts and (not refused_cart) and isinstance(value, str) and (value in self.rows):
                    if counts[0] <= 0 and (not _sxin_rows(observation, value)):
                        self.dropped.add(value)
                    elif counts[0] > 0:
                        self.dropped.discard(value)
            lines = [i for i in self.cart_ids() if not self.sold_out(i) and i not in self.dropped]
            if len(lines) >= len(self.built):
                self.built = lines
        if name == self.roles.get('search') and self.names_code(args):
            self.code_tries.append(bool(self.gather_records(observation)))
            self.codes_dead = len(self.code_tries) >= 2 and (not any(self.code_tries))
        if name == self.roles.get('search') and self.gather_records(observation):
            self.searched = (self.searched + [dict(args)])[-8:]
        if name == self.roles.get('cart_view'):
            self.cart_view = observation
            self.cart_seen_at = self.step
        if self.is_buy(name, args):
            self.buys += 1
            if not reply.get('finished'):
                self.refused_at = self.step
                self.refused_cart = {i: self.sx_held_units(i) or 0 for i in self.cart_ids() if (self.sx_held_units(i) or 0) > 0}
        text = self.show(observation) + paged + trimmed
        probe = self.take_probe()
        if probe:
            text += '\n' + probe
        if name not in plain and (not ending):
            text += self.cheapest_here([observation] + self.paged_obs) + self.cap_ignored(name, args, observation) + self.unsaid_note(name, args, observation)
        base = text
        proof = self.sx_evidence(observation)
        if proof:
            text += '\n' + proof
        if name == self.roles.get('cart') and any((_count(v) == 0 for v in args.values() if not isinstance(v, str))):
            if any((isinstance(v, str) and v in self.rows and _sxin_rows(observation, v) for v in args.values())):
                text += '\n[Aura] A count of 0 left that line in the cart: this tool adds the count to the line, so a negative count takes units off.'
        self.note_sold = False
        lines = self.freeform_lines(observation)
        if lines:
            before = self.version
            meaning = self.sx_take_note(lines)
            if meaning:
                text += '\n[note read] ' + meaning + '. Apply this change to your picks before checking out.'
            if meaning and self.version > before and self.is_buy(name, args) and (not reply.get('finished')) and (not self.finished):
                text += self.sx_late_fit()
        refused = self.is_buy(name, args) and (not reply.get('finished'))
        again = refused and any((line in self.sx_spoken(observation) for line in self.sold_lines))
        loose = self.note_sold and (refused or (not self.note_named and (not self.is_buy(name, args))))
        if (loose or again) and self.cart_ids() and (not self.finished):
            seen = self.find_sold()
            if seen:
                text += "\n[Aura re-read the cart's lines after the refusal]\n" + seen
        self.note_sold = False
        swap = self.swap_hint()
        if swap:
            text += '\n' + swap
        if refused and (not self.finished):
            approved = self.approved_note()
            if approved:
                text += '\n[Aura] ' + approved
        if name == self.roles.get('cart') and self.bound and (not self.finished):
            misfit = self.fit_faults()
            if misfit:
                text += '\n[Aura] These lines do not work together yet: ' + '; '.join(misfit)
        if name == self.roles.get('cart') and (not self.finished):
            self.turn_carted = True
        if name in readers and (not ending) and (not self.finished) and (not self.env.kept):
            text += self.early_line()
        if not self.turn_carted and (not self.finished) and (not self.env.kept) and (not ending or not reply.get('finished')):
            text += self.change_walk()
        if self.queued:
            text += "\n[notes seen on Aura's own calls] " + ' | '.join(self.queued)
            self.queued = []
        if name in readers:
            self.read_cache[mark] = (self.version, self.step, base)
        if reply.get('finished'):
            text += ' [episode finished]'
        return text

    def run(self) -> list[dict[str, Any]]:
        if self.finished:
            return self.trace
        self.read_request()
        if self._boot_loom < 0:
            return self.trace
        self.trace.append({'kind': 'brief', 'brief': self.brief})
        opening = self.view.get('opening')
        if opening is not None:
            opening = _sxrestore(opening)
            self.ingest_observation(opening)
        moved = self.opening_moves() if not self.finished else ''
        self.env.gap = self.limits.env_gap
        intro = self.intro_text(opening, moved)
        self.chat = [{'role': 'system', 'content': GUIDE + FORK_APPENDIX + (SEVERAL if self.limits.several_asked else '')}, {'role': 'user', 'content': intro}]
        self.work(self.limits.loop_calls, self.limits.spend_hard)
        self.close_episode()
        self.episode_cart_safety('run')
        self.trace.append({'kind': 'end', 'finished': self.finished, 'steps': self.step, 'cost': round(self.cost, 5), 'calls': self.calls, 'spend': round(self.spend_guard.total, 5)})
        return self.trace

    def intro_text(self, opening, moved):

        if 0:

            pass
        intro = "SHOPPER'S REQUEST:\n" + self.request
        if opening is not None:
            intro += '\n\nWHAT THE STORE SHOWS FIRST:\n' + self.show(opening)
        if moved:
            intro += '\n\nAura has searched for each item and read some of its listings (one step each):\n' + moved + '\nJudge these against the requirements and search further only for what is still missing.' + self.aside()
        else:
            intro += '\n\nStart by searching for each item in its category and opening several listings in full, so the interviewer can see which properties these listings carry.' + self.aside()
        return intro

    def close_episode(self):
        if not self.finished:
            turned = self.finish(again=True)
            if turned and (not self.finished) and (not self.broke) and (not self.no_credit) and (self.left() > 1):
                self.chat.append({'role': 'user', 'content': '[Aura] Aura tried to end the episode and ' + turned + '\nApply what the store says, then finish.' + self.aside()})
                self.work(self.loop_calls + self.limits.again_calls, self.limits.spend_hard + self.limits.again_spend)
            if not self.finished:
                self.finish()
            if not self.finished:
                self.episode_cart_safety('close_episode')

    def work(self, loop_cap: int, spend_cap: float) -> None:
        if spend_cap < -1.0:
            return
        for _ in range(self.limits.crash_turns):
            try:
                self.turns(loop_cap, spend_cap)
                return
            except Exception as exc:
                self.trace.append({'kind': 'crash', 'error': f'{type(exc).__name__}: {exc}'[:400]})
                self.sx_answer_open_calls()

    def sx_answer_open_calls(self) -> None:
        at = next((n for n in range(len(self.chat) - 1, -1, -1) if self.chat[n].get('tool_calls')), None)
        if at is None:
            return
        done = {m.get('tool_call_id') for m in self.chat[at + 1:]}
        for call in self.chat[at]['tool_calls']:
            if call['id'] not in done:
                self.chat.append({'role': 'tool', 'tool_call_id': call['id'], 'content': 'The call may not have run: something went wrong on the way. Look at the state before you repeat it.'})
        note = self.aside().strip()
        if note:
            self.chat.append({'role': 'user', 'content': note})

    def turns(self, loop_cap: int, spend_cap: float) -> None:
        idle = 0
        while not self.finished and (not self.broke) and (self.left() > 0) and (self.loop_calls < loop_cap) and (self.cost < spend_cap) and (self.clock() < self.limits.last_turn or (not self.cart_ids() and self.model_room() > self.limits.empty_room)):
            if self.may_interview():
                summary = self.sx_interview()
                if summary:
                    self.chat.append({'role': 'user', 'content': summary + self.aside()})
                continue
            self.trim()
            self.loop_calls += 1
            messages, tools = self.context()
            message = self.think('loop', messages, tools=tools)
            if message is None:
                self.misses += 1
                if self.no_credit or self.call_cap_hit():
                    break
                if self.misses > self.limits.miss_turns:
                    if self.clock() >= self.limits.outage_by:
                        break
                    time.sleep(self.limits.brief_gap)
                continue
            calls = []
            for number, call in enumerate(message.get('tool_calls') or []):
                if not isinstance(call, dict):
                    continue
                self.sx_clean_call(call, calls, number)
            content = message.get('content')
            if not isinstance(content, str):
                content = _dump(content) if content else ''
            if not calls:
                idle += 1
                self.chat.append({'role': 'assistant', 'content': content or '(no call)'})
                self.chat.append({'role': 'user', 'content': 'Call one of the tools to continue.' + self.aside()})
                if idle >= 3:
                    break
                continue
            idle = 0
            committing = {self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse')} - {None}
            if not self.asked and self.roles.get('ask') and (self.msgs_free() > 0) and any((c['function']['name'] in committing for c in calls)) and (self.left() > self.limits.ask_keep) and (self.clock() <= self.limits.ask_by):
                self.chat.append({'role': 'assistant', 'content': content or None, 'tool_calls': calls})
                for call in calls:
                    self.chat.append({'role': 'tool', 'tool_call_id': call['id'], 'content': 'Not run (no step used): the shopper is asked first.'})
                summary = self.sx_interview()
                self.chat.append({'role': 'user', 'content': (summary or 'The interviewer had nothing to ask.') + self.aside()})
                continue
            self.answer_turn(content, calls)

    def sx_clean_call(self, call, calls, number):
        fn = call.get('function') if isinstance(call.get('function'), dict) else {}
        raw = fn.get('arguments')
        parsed = raw if isinstance(raw, dict) else _json_obj(raw) if isinstance(raw, str) and raw.strip() else {}
        calls.append({'id': str(call.get('id') or f'k{self.loop_calls}_{number}'), 'type': 'function', 'function': {'name': str(fn.get('name') or ''), 'arguments': _dump(parsed if isinstance(parsed, dict) else {})}})

    def answer_turn(self, content, calls):

        if 0:

            pass
        self.chat.append({'role': 'assistant', 'content': content or None, 'tool_calls': calls})
        self.trace.append({'kind': 'turn', 'text': content[:300], 'calls': [c['function'] for c in calls]})
        replies = self.run_calls(calls)
        for index, (cid, text) in enumerate(replies):
            if index == len(replies) - 1:
                text += self.aside()
            self.chat.append({'role': 'tool', 'tool_call_id': cid, 'content': text})

def agent_main(problem_data: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        episode = Loom(problem_data)
    except Exception as exc:
        return [{'kind': 'crash', 'error': f'{type(exc).__name__}: {exc}'[:400]}]
    try:
        episode.run()
    except Exception as exc:
        episode.trace.append({'kind': 'crash', 'error': f'{type(exc).__name__}: {exc}'[:400]})
        try:
            if not episode.finished:
                episode.finish()
        except Exception as again:
            episode.trace.append({'kind': 'crash', 'error': f'{type(again).__name__}: {again}'[:400]})
            try:
                episode.bare_finish()
            except Exception as last:
                episode.trace.append({'kind': 'crash', 'error': f'{type(last).__name__}: {last}'[:400]})
    try:
        episode.trace.append(episode.sx_record())
    except Exception as exc:
        episode.trace.append({'kind': 'crash', 'error': f'{type(exc).__name__}: {exc}'[:400]})
    return list(episode.trace)
__all__ = ['agent_main']
