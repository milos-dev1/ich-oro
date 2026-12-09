"""layouts.py: the 10 tool layouts the gate stubs serve (9 race layouts from base_rethink report 2b + the harness 'syn' stress layout).
Each layout = tools (schemas as served to the agent) + an adapter spec that maps the layout's tools onto a canonical store backend.
Field maps are {layout_key: canonical_field}; canonical row fields: id name brand aisle desc price stock seller notes facts qty.
Fidelity: 'real'   = schema taken verbatim from a pack tools.json (kept in data/schemas/: r42, r45, r46, s160, syn).
          'argname'= tool/arg names, enums and observation keys reconstructed from live traces; constraints (min/max, maxItems) are guesses."""
import os
import json, copy, os
HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMAS = os.path.join(os.path.dirname(HERE), "data", "schemas")   # tools.json schemas of the layouts that come from a real pack (schema only: no tasks, no catalog)

def S(t="string", **k): d = {"type": t}; d.update(k); return d
def ID(): return S(minLength=1, maxLength=64)
def tool(name, desc, props, req=()):
    return {"name": name, "description": desc, "parameters": {"type": "object", "additionalProperties": False, "required": list(req), "properties": props}}
def from_pack(name):
    return json.load(open(os.path.join(SCHEMAS, name + ".json")))["tools"]

LAYOUTS = {}
def add(name, **kw): kw["name"] = name; LAYOUTS[name] = kw

# ---- r36 (w-c6f196 ~ races 36-37): argname ----
add("r36", fidelity="argname", native=None, source="trace winner r36 Markkefir (arg names + obs keys); report 2b row 1",
    tools=[
      tool("lookup", "Search the listings. search_how=search runs a keyword search on phrase or lists a product_class; page with batch.",
           {"phrase": S(maxLength=200), "product_class": S(maxLength=100), "manufacturer": S(maxLength=100), "search_how": S(enum=["search", "match"]), "batch": S("integer", minimum=1), "limit_bound": S("integer", minimum=1, maximum=50)}, ["search_how"]),
      tool("line_up_items", "Compare listings side by side.", {"target_skus": S("array", items=ID(), minItems=1, maxItems=8)}, ["target_skus"]),
      tool("examine", "One listing in full.", {"target_listing": ID()}, ["target_listing"]),
      tool("say_buyer", "Send a message to the shopper and get the reply.", {"words": S(minLength=1, maxLength=2000)}, ["words"]),
      tool("set_selection", "Change the basket: insert or remove units of one item.", {"item_id_number": ID(), "change": S(enum=["insert", "remove"]), "amount_total": S("integer", minimum=1, maximum=5)}, ["item_id_number", "change", "amount_total"]),
      tool("my_items_list", "Show the basket and the amount due.", {}, []),
      tool("buy_now", "Place the order. The visit ends.", {}, []),
      tool("refuse_order", "Decline without ordering. The visit ends.", {}, []),
    ],
    searches=[dict(tool="lookup", fixed={"search_how": "search"}, q="phrase", kind="text", page=("batch", "pagenum")),
              dict(tool="lookup", fixed={"search_how": "search"}, q="product_class", kind="aisle", page=("batch", "pagenum"))],
    search_out=dict(fmt="kv", rows="search_items", count="tally_number", next="result_next_token",
                    row={"item_id": "id", "item_headline": "name", "producer": "brand", "unit_price": "price", "in_stock": "stock", "area": "aisle", "description": "desc"}),
    details=[dict(tool="examine", arg="target_listing", wrap="value",
                  out={"item_id": "id", "item_headline": "name", "producer": "brand", "unit_price": "price", "in_stock": "stock", "seller_notes": "notes", "area": "aisle", "attributes_table": "facts", "description": "desc"})],
    compare=dict(tool="line_up_items", arg="target_skus", rows="search_items", unres="ids_absent", fmt="kv",
                 row={"item_id": "id", "item_headline": "name", "producer": "brand", "unit_price": "price", "in_stock": "stock", "seller_notes": "notes", "area": "aisle", "attributes_table": "facts", "description": "desc"}),
    ask=dict(tool="say_buyer", arg="words"),
    cart=dict(tool="set_selection", style="verb", id="item_id_number", qty="amount_total", verb="change", plus="insert", minus="remove", result=dict(kind="line", out={"item_amount": "qty", "item_id": "id"})),
    view=dict(tool="my_items_list", lines="current_contents", total="amount_due_cost", line={"item_amount": "qty", "item_headline": "name", "item_id": "id", "unit_price": "price"}),
    allow=None,
    buy=dict(tool="buy_now", fixed={}, ok={"applied": True}), decline=dict(tool="refuse_order", fixed={}, ok={"applied": True}))

# ---- r38 (w-308858): argname ----
add("r38", fidelity="argname", native=None, source="trace winner r38 Cahokia; report 2b row 2",
    tools=[
      tool("seek", "Search the listings. kindChoice=words runs a keyword search on textInput; kindChoice=category lists productShelf; page with nextNext.",
           {"kindChoice": S(enum=["words", "category"]), "textInput": S(maxLength=200), "productShelf": S(maxLength=100), "nextNext": S(maxLength=32)}, ["kindChoice"]),
      tool("itemExamine", "One listing in full, with its facts and seller note.", {"chosenListingId": ID()}, ["chosenListingId"]),
      tool("buyerMessage", "Send a message to the shopper and get the reply.", {"chatBody": S(minLength=1, maxLength=2000)}, ["chatBody"]),
      tool("addToBasket", "Set the basket to these lines (idCode, itemQty).", {"fullRows": S("array", maxItems=8, items={"type": "object", "additionalProperties": False, "required": ["idCode"], "properties": {"idCode": ID(), "itemQty": S("integer", minimum=1, maximum=5)}})}, ["fullRows"]),
      tool("itemsBag", "Show the basket and the total.", {}, []),
      tool("orderFinalize", "Place the order. The visit ends.", {}, []),
      tool("pass", "Decline without ordering. The visit ends.", {}, []),
    ],
    searches=[dict(tool="seek", fixed={"kindChoice": "words"}, q="textInput", kind="text", page=("nextNext", "cursor")),
              dict(tool="seek", fixed={"kindChoice": "category"}, q="productShelf", kind="aisle", page=("nextNext", "cursor"))],
    search_out=dict(fmt="dict", rows="page_hits", count="all_matches", next="result_more",
                    row={"available": "stock", "department": "aisle", "description": "desc", "item_item_id": "id", "label_line": "name", "make": "brand", "price": "price", "storefront": "seller"}),
    details=[dict(tool="itemExamine", arg="chosenListingId", wrap=None,
                  out={"available": "stock", "department": "aisle", "description": "desc", "facts": "facts", "good_to_know_text": "notes", "item_item_id": "id", "label_line": "name", "make": "brand", "price": "price", "storefront": "seller"})],
    compare=None,
    ask=dict(tool="buyerMessage", arg="chatBody"),
    cart=dict(tool="addToBasket", style="array", arg="fullRows", id="idCode", qty="itemQty", result=dict(kind="flag", out={"is_accepted": True})),
    view=dict(tool="itemsBag", lines="current_bag", total="cart_total_price", line={"item_item_id": "id", "label_line": "name", "line_pieces": "qty", "price": "price"}),
    allow=None,
    buy=dict(tool="orderFinalize", fixed={}, ok={"is_accepted": True}), decline=dict(tool="pass", fixed={}, ok={"is_accepted": True}))

# ---- r42 (w-e4faf6, r39-r42): real, Tester pack r42surf ----
add("r42", fidelity="real", native="r42", source="data/schemas/r42.json (tools.json schema of the r42 surface)",
    tools=from_pack("r42"),
    searches=[dict(tool="HuntListings", fixed={"MethodType": "freetext"}, q="Needle", kind="text", page=("Leaf", "pagenum")),
              dict(tool="HuntListings", fixed={"MethodType": "attributes"}, q="Range", kind="aisle", page=("Leaf", "pagenum"))],
    search_out=dict(fmt="dict", rows="rows_list", count="num_hits_number", next="continue_with",
                    row={"brand": "brand", "id": "id", "in_stock": "stock", "offer_sold_by": "seller", "shelf": "aisle", "summary": "desc", "title": "name", "value": "price"}),
    details=[dict(tool="ShowItem", arg="ItemRef", wrap=None,
                  out={"brand": "brand", "facts": "facts", "good_to_know": "notes", "id": "id", "in_stock": "stock", "offer_sold_by": "seller", "shelf": "aisle", "summary": "desc", "title": "name", "value": "price"})],
    compare=dict(tool="Weigh", arg="ChosenItems", rows="rows_list", unres="unmatched", fmt="dict",
                 row={"brand": "brand", "facts": "facts", "good_to_know": "notes", "id": "id", "in_stock": "stock", "offer_sold_by": "seller", "shelf": "aisle", "summary": "desc", "title": "name", "value": "price"}),
    ask=dict(tool="SayShopper", arg="Line"),
    cart=dict(tool="AddItem", style="array", arg="BasketLinesList", id="Ref", qty="ItemAmount", result=dict(kind="basket", lines="bag_items", total="subtotal", line={"id": "id", "item_qty": "qty", "title": "name", "value": "price"})),
    view=None,
    allow=dict(tool="RemainingSummary", wrap="lazave", out={"allowance_unspent": "left", "drawn_down_so_far": "used"}),
    buy=dict(tool="CloseOrder", fixed={"HowChoice": "commit"}, ok={"success_flag": True}), decline=dict(tool="CloseOrder", fixed={"HowChoice": "pass"}, ok={"success_flag": True}))

# ---- r43a (w-22cbd9, r42-43): argname ----
add("r43a", fidelity="argname", native=None, source="trace winner r43 REIGN (epoch w-22cbd9); report 2b row 4",
    tools=[
      tool("listings_lookup", "Search the listings by keywords. page_number_num pages through results.", {"search_terms": S(minLength=1, maxLength=200), "page_number_num": S("integer", minimum=1)}, ["search_terms"]),
      tool("full_specs_of_item", "The attribute sheet of one listing.", {"chosen_listing_id": ID()}, ["chosen_listing_id"]),
      tool("offer_examine", "One listing as shown, with the seller's remarks.", {"listing_id_code": ID()}, ["listing_id_code"]),
      tool("shopper_ask", "Send a message to the shopper and get the reply.", {"text_text": S(minLength=1, maxLength=2000)}, ["text_text"]),
      tool("item_set", "Set the basket to these entries.", {"entries": S("array", maxItems=8, items={"type": "object", "additionalProperties": False, "required": ["item_id_key"], "properties": {"item_id_key": ID(), "item_qty": S("integer", minimum=1, maximum=5)}})}, ["entries"]),
      tool("summary_my_items", "Show the basket and the total.", {}, []),
      tool("request_conclude", "Finish. lookup_how=buy places the order, lookup_how=refuse declines. Give a short rationale.", {"lookup_how": S(enum=["buy", "refuse"]), "rationale": S(minLength=1, maxLength=1000)}, ["lookup_how", "rationale"]),
    ],
    searches=[dict(tool="listings_lookup", fixed={}, q="search_terms", kind="text", page=("page_number_num", "pagenum"))],
    search_out=dict(fmt="dict", rows="listings", count="count", next="continue_with_token",
                    row={"description": "desc", "item_list_price": "price", "item_ref": "id", "label_line": "name", "on_hand": "stock", "producer": "brand", "product_shelf": "aisle", "seller": "seller"}),
    details=[dict(tool="full_specs_of_item", arg="chosen_listing_id", wrap=None, out={"attributes_table": "facts", "item_ref": "id", "label_line": "name"}),
             dict(tool="offer_examine", arg="listing_id_code", wrap=None,
                  out={"description": "desc", "item_list_price": "price", "item_ref": "id", "label_line": "name", "on_hand": "stock", "producer": "brand", "product_shelf": "aisle", "remarks_section": "notes", "seller": "seller"})],
    compare=None,
    ask=dict(tool="shopper_ask", arg="text_text"),
    cart=dict(tool="item_set", style="array", arg="entries", id="item_id_key", qty="item_qty", result=dict(kind="basket", lines="selection_lines", total="cart_total_total", line={"item_list_price": "price", "item_ref": "id", "label_line": "name", "units": "qty"})),
    view=dict(tool="summary_my_items", lines="selection_lines", total="cart_total_total", line={"item_list_price": "price", "item_ref": "id", "label_line": "name", "units": "qty"}),
    allow=None,
    buy=dict(tool="request_conclude", fixed={"lookup_how": "buy"}, extra={"rationale": "Chosen listings fit the request."}, ok={"applied": True}),
    decline=dict(tool="request_conclude", fixed={"lookup_how": "refuse"}, extra={"rationale": "Nothing in stock fits the request."}, ok={"applied": True}))

# ---- r43b (the 'r43' row of report 2b): argname ----
add("r43b", fidelity="argname", native=None, source="trace study_r44/r43/fb (27k listings_lookup calls); report 2b row 5",
    tools=[
      tool("listings_lookup", "Search the listings. start is the row offset.", {"search_for_input": S(minLength=1, maxLength=200), "start": S("integer", minimum=0)}, ["search_for_input"]),
      tool("item_inspect", "One listing in full.", {"ref": ID()}, ["ref"]),
      tool("options_weigh", "Compare listings side by side.", {"skus": S("array", items=ID(), minItems=1, maxItems=8)}, ["skus"]),
      tool("message", "Send a message to the shopper and get the reply.", {"message_text": S(minLength=1, maxLength=2000)}, ["message_text"]),
      tool("selection_add", "Hold or drop units of one item.", {"item_key": ID(), "item_units": S("integer", minimum=1, maximum=5), "verb_kind": S(enum=["hold", "drop"])}, ["item_key", "verb_kind"]),
      tool("list_my_items", "Show the basket and the running total.", {}, []),
      tool("item_finalize", "Place the order. The visit ends.", {}, []),
      tool("request_stand_down", "Decline without ordering. The visit ends.", {}, []),
    ],
    searches=[dict(tool="listings_lookup", fixed={}, q="search_for_input", kind="text", page=("start", "offset"))],
    search_out=dict(fmt="dict", rows="page_matches", count="found_count", next="continue_with_token",
                    row={"category": "aisle", "make": "brand", "name_line": "name", "price": "price", "ready": "stock", "ref_ref": "id", "seller": "seller", "write_up": "desc"}),
    details=[dict(tool="item_inspect", arg="ref", wrap=None,
                  out={"category": "aisle", "item_from_the_seller": "notes", "make": "brand", "name_line": "name", "particulars": "facts", "price": "price", "ready": "stock", "ref_ref": "id", "seller": "seller", "write_up": "desc"})],
    compare=dict(tool="options_weigh", arg="skus", rows="page_matches", unres="ids_unresolved", fmt="dict",
                 row={"category": "aisle", "item_from_the_seller": "notes", "make": "brand", "name_line": "name", "particulars": "facts", "price": "price", "ready": "stock", "ref_ref": "id", "seller": "seller", "write_up": "desc"}),
    ask=dict(tool="message", arg="message_text"),
    cart=dict(tool="selection_add", style="verb", id="item_key", qty="item_units", verb="verb_kind", plus="hold", minus="drop", result=dict(kind="line", out={"item_count": "qty", "ref_ref": "id"})),
    view=dict(tool="list_my_items", lines="basket_lines", total="order_running_total", line={"item_count": "qty", "name_line": "name", "price": "price", "ref_ref": "id"}),
    allow=None,
    buy=dict(tool="item_finalize", fixed={}, ok={"went_through": True}), decline=dict(tool="request_stand_down", fixed={}, ok={"went_through": True}))

# ---- r45 (w-af70e9): real, Tester pack r45surf ----
add("r45", fidelity="real", native="r45", source="data/schemas/r45.json (tools.json schema of the r45 surface)",
    tools=from_pack("r45"),
    searches=[dict(tool="ItemsSeek", fixed={"HowType": "text"}, q="FreeQ", kind="text", page=("MarkerToken", "cursor")),
              dict(tool="ItemsSeek", fixed={"HowType": "department"}, q="ProductAisle", kind="aisle", page=("MarkerToken", "cursor"))],
    search_out=dict(fmt="dict", rows="search_matches", count="num_hits_number", next="next_token_key",
                    row={"amount_cents": "price", "area": "aisle", "desc": "desc", "manufacturer_label": "brand", "name_line": "name", "on_hand": "stock", "product_id_code": "id", "seller": "seller"}),
    details=[dict(tool="OfferExamine", arg="Ref", wrap=None,
                  out={"amount_cents": "price", "area": "aisle", "desc": "desc", "facts": "facts", "manufacturer_label": "brand", "name_line": "name", "on_hand": "stock", "product_id_code": "id", "seller": "seller", "seller_notes": "notes"})],
    compare=None,
    ask=dict(tool="BuyerSay", arg="Text"),
    cart=dict(tool="HoldToCart", style="array", arg="SelectionSet", id="ItemIdKey", qty="LineHowMany", result=dict(kind="basket", lines="basket_lines", total="owed", line={"amount_cents": "price", "item_units": "qty", "name_line": "name", "product_id_code": "id"})),
    view=None, allow=None,
    buy=dict(tool="OrderEnd", fixed={"SearchWay": "buy"}, ok={"was_fine": True}), decline=dict(tool="OrderEnd", fixed={"SearchWay": "abstain"}, ok={"was_fine": True}))

# ---- r46 (w-bfce60): real, Tester pack r46surf ----
add("r46", fidelity="real", native="r46", source="data/schemas/r46.json (tools.json schema of the r46 surface)",
    tools=from_pack("r46"),
    searches=[dict(tool="Seek", fixed={"SearchWay": "words"}, q="TextInput", kind="text", page=("BookmarkToken", "cursor")),
              dict(tool="Seek", fixed={"SearchWay": "aisle"}, q="Group", kind="aisle", page=("BookmarkToken", "cursor"))],
    search_out=dict(fmt="dict", rows="entries", count="result_tally", next="next_page",
                    row={"brand": "brand", "category": "aisle", "cost_amount": "price", "details_text": "desc", "in_stock": "stock", "item_label": "name", "item_product_id": "id", "seller": "seller"}),
    details=[dict(tool="Specs", arg="ItemIdKey", wrap=None, out={"facts": "facts", "item_label": "name", "item_product_id": "id"}),
             dict(tool="ShowOffer", arg="WhichListingId", wrap=None,
                  out={"brand": "brand", "category": "aisle", "cost_amount": "price", "details_text": "desc", "good_to_know": "notes", "in_stock": "stock", "item_label": "name", "item_product_id": "id", "seller": "seller"})],
    compare=dict(tool="MatchUpOptions", arg="PickedListings", rows="entries", unres="unmatched_list", fmt="dict",
                 row={"brand": "brand", "category": "aisle", "cost_amount": "price", "details_text": "desc", "good_to_know": "notes", "in_stock": "stock", "item_label": "name", "item_product_id": "id", "seller": "seller"}),
    ask=dict(tool="SayShopper", arg="ChatWords"),
    cart=dict(tool="StashSelection", style="array", arg="FullSelection", id="WhichId", qty="AmountWanted", result=dict(kind="basket", lines="contents_lines", total="order_total_price", line={"cost_amount": "price", "item_label": "name", "item_product_id": "id", "qty_held": "qty"})),
    view=None,
    allow=dict(tool="BalanceSummary", wrap=None, out={"messages_used": "used", "messages_left": "left"}),
    buy=dict(tool="FinalizeSelection", fixed={}, ok={"completed": True}), decline=dict(tool="AbstainRequest", fixed={}, ok={"completed": True}))

# ---- r47: argname (existing harness r47 stub = traces of race 47) ----
def _r47_tools():
    return [
      tool("lookup", "Search the listings by keywords. 10 rows per page.", {"searchSearchFor": S(maxLength=200), "rowFirst": S("integer", minimum=0)}, ["searchSearchFor"]),
      tool("listShelf", "List the listings in one product aisle.", {"productAisle": S(maxLength=100), "beginAtFrom": S("integer", minimum=0)}, ["productAisle"]),
      tool("showDetails", "Return one listing in full, with its facts and seller notes.", {"itemIdKey": ID()}, ["itemIdKey"]),
      tool("matchUpOptions", "Compare listings side by side.", {"entries": S("array", minItems=1, maxItems=8, items=ID())}, ["entries"]),
      tool("askBuyer", "Send a message to the shopper and get the reply.", {"say": S(minLength=1, maxLength=2000)}, ["say"]),
      tool("holdSelection", "Set the basket to these lines (itemRef, n) and get the basket back.", {"stuff": S("array", maxItems=8, items={"type": "object", "additionalProperties": False, "required": ["itemRef"], "properties": {"itemRef": ID(), "n": S("integer", minimum=1, maximum=5)}})}, ["stuff"]),
      tool("bagList", "Show the current basket and the amount due.", {}, []),
      tool("checkout", "Place the order for the basket. The visit ends.", {}, []),
      tool("abstainNow", "Decline the request without ordering. The visit ends.", {}, []),
    ]
_R47ROW = {"brand": "brand", "cost_amount": "price", "description": "desc", "in_stock": "stock", "item_headline": "name", "item_id_code": "id", "item_shelf": "aisle", "seller_name": "seller"}
add("r47", fidelity="argname", native=None, source="trace race 47 (study_r47_traces) + harness_r47 r47_tools(); constraints guessed",
    tools=_r47_tools(),
    searches=[dict(tool="lookup", fixed={}, q="searchSearchFor", kind="text", page=("rowFirst", "offset")),
              dict(tool="listShelf", fixed={}, q="productAisle", kind="aisle", page=("beginAtFrom", "offset"))],
    search_out=dict(fmt="dict", rows="matches_list", count="tally_number", next="onward", row=_R47ROW),
    details=[dict(tool="showDetails", arg="itemIdKey", wrap=None, out=dict(_R47ROW, item_details="facts", seller_notes_section="notes"))],
    compare=dict(tool="matchUpOptions", arg="entries", rows="matches_list", unres="skipped_list", fmt="dict", row=dict(_R47ROW, seller_notes_section="notes")),
    ask=dict(tool="askBuyer", arg="say"),
    cart=dict(tool="holdSelection", style="array", arg="stuff", id="itemRef", qty="n", result=dict(kind="basket", lines="current_selection", total=None, line={"item_id_code": "id", "units_total": "qty"})),
    view=dict(tool="bagList", lines="current_selection", total="order_amount_due", line={"cost_amount": "price", "item_headline": "name", "item_id_code": "id", "units_total": "qty"}),
    allow=None,
    buy=dict(tool="checkout", fixed={}, ok={"accepted": True}), decline=dict(tool="abstainNow", fixed={}, ok={"accepted": True}))

# ---- s160: real, r48surf tools.json (live qualifying surface) ----
_S160ROW = {"about_text": "desc", "aisle_name": "aisle", "brand": "brand", "id": "id", "name": "name", "price": "price", "stock_ok": "stock"}
add("s160", fidelity="real", native=None, source="data/schemas/s160.json (tools.json schema of the qualifying suite-160 surface; schema only, no suite tasks); output shapes from live traces",
    tools=from_pack("s160"),
    searches=[dict(tool="find_goods", fixed={}, q="free_search_for", kind="text", page=("token_token", "cursor"))],
    search_out=dict(fmt="dict", rows="listings_set", count="count_count", next="further", row=_S160ROW),
    details=[dict(tool="detail_product", arg="chosen_item_id", wrap=None, out=dict(_S160ROW, facts="facts"))],
    compare=dict(tool="contrast_products", arg="chosen_listings", rows="listings_set", unres=None, fmt="dict", row=dict(_S160ROW, facts="facts"), cap_variant=4),
    ask=dict(tool="contact_customer", arg="note_text"),
    cart=dict(tool="put_quantity", style="verb", id="article", qty="count_needed", verb="verb_type", plus="plus", minus="discard", default_qty=1, result=dict(kind="line", out={"id": "id", "qty": "qty"})),
    view=dict(tool="trolley_contents", lines="lines_lines", total="grand_total_cost", line={"id": "id", "name": "name", "price": "price", "qty": "qty"}),
    allow=None,
    buy=dict(tool="submit_purchase", fixed={}, ok={"fine": True}, empty={"issue": "nothing selected"}), decline=dict(tool="decline", fixed={}, ok={"fine": True}))

# ---- syn: harness stress layout (rmix40-syn) ----
add("syn", fidelity="real", native="syn", source="data/schemas/syn.json (synthetic tool names, not a race layout)",
    tools=from_pack("syn"),
    searches=[dict(tool="Rummage", fixed={"Mode": "phrase"}, q="Phrase", kind="text", page=("Cursor", "cursor")),
              dict(tool="Rummage", fixed={"Mode": "shelf"}, q="Shelf", kind="aisle", page=("Cursor", "cursor"))],
    search_out=dict(fmt="dict", rows="hits", count="hit_count", next="cursor_next",
                    row={"blurb": "desc", "code": "id", "label": "name", "maker": "brand", "price_value": "price", "section": "aisle", "stocked": "stock", "vendor": "seller"}),
    details=[dict(tool="Particulars", arg="Code", wrap=None, out={"attributes": "facts", "code": "id", "label": "name"}),
             dict(tool="Glimpse", arg="Ticket", wrap=None,
                  out={"blurb": "desc", "code": "id", "label": "name", "maker": "brand", "price_value": "price", "section": "aisle", "stocked": "stock", "vendor": "seller", "vendor_remarks": "notes"})],
    compare=dict(tool="SetBeside", arg="Codes", rows="hits", unres="missing", fmt="dict",
                 row={"blurb": "desc", "code": "id", "label": "name", "maker": "brand", "price_value": "price", "section": "aisle", "stocked": "stock", "vendor": "seller", "vendor_remarks": "notes"}),
    ask=dict(tool="TalkToClient", arg="Utterance"),
    cart=dict(tool="PackTrolley", style="array", arg="Contents", id="Code", qty="Count", result=dict(kind="basket", lines="trolley", total="grand_total", line={"code": "id", "count": "qty", "label": "name", "price_value": "price"})),
    view=None,
    allow=dict(tool="TalkAllowance", wrap=None, out={"said": "used", "left": "left"}),
    buy=dict(tool="Checkout", fixed={}, ok={"closed": True}), decline=dict(tool="Withdraw", fixed={}, ok={"closed": True}))

ORDER = ["r36", "r38", "r42", "r43a", "r43b", "r45", "r46", "r47", "s160", "syn"]
REPORT_LAYOUT_ROWS = {"r36": "w-c6f196 (~r36-37)", "r38": "w-308858 (~r38)", "r42": "w-e4faf6 (~r39-42, r42surf)", "r43a": "w-22cbd9 (~r42-43)", "r43b": "r43",
                      "r45": "w-af70e9 (~r44-45, r45surf)", "r46": "w-bfce60 (~r45-46, r46surf)", "r47": "r47", "s160": "qualifying suite 160 (r48surf)", "syn": "(harness stress layout, not a race)"}

def tools_json(name):
    return {"tools": [dict(t, handler=t.get("handler") or ("gate_" + name + "_" + t["name"])) for t in LAYOUTS[name]["tools"]]}

def served_tools(name, nodesc=False, noenum=False):
    ts = copy.deepcopy(LAYOUTS[name]["tools"])
    for t in ts:
        if nodesc: t["description"] = ""
        if noenum:
            def strip(o):
                if isinstance(o, dict):
                    o.pop("enum", None)
                    for v in o.values(): strip(v)
                elif isinstance(o, list):
                    for v in o: strip(v)
            strip(t["parameters"])
        t.pop("handler", None)
        if os.environ.get("GATE_R43A_RATIONALE_OPTIONAL") and t["name"] == "request_conclude":
            t["parameters"]["required"] = [r for r in t["parameters"].get("required", []) if r != "rationale"]
    return ts

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(HERE), "layouts")
    for n in ORDER:
        d = os.path.join(out, n); os.makedirs(d, exist_ok=True)
        json.dump(tools_json(n), open(os.path.join(d, "tools.json"), "w"), indent=1)
        json.dump({"layout": n, "fidelity": LAYOUTS[n]["fidelity"], "native_backend": LAYOUTS[n]["native"], "source": LAYOUTS[n]["source"], "report_row": REPORT_LAYOUT_ROWS[n]}, open(os.path.join(d, "meta.json"), "w"), indent=1)
        print(n, LAYOUTS[n]["fidelity"], [t["name"] for t in LAYOUTS[n]["tools"]])
