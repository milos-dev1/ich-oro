"""Run chatty requests through the extract validators and query builders without a live model.

Each request is paired with the unusable product a weak reply might give. The validation and
fallback path must still return the real item phrase and a first query that names it.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from myagents import oro_v0_core as agent  # noqa: E402

SAMPLES = [
    ("Okay so my sister's wedding is in June and I actually got half the outfit sorted, but for a formal occasion I still need a black evening dress, size 8, nothing too cheap", "formal occasion", "black evening dress"),
    ("My old desktop died last night. The input voltage on the board is 110-240V and I'm looking for a power supply, around 650 watts, thanks", "input voltage", "power supply"),
    ("Hi! Material matters a lot to me, I want linen or wool, like a nice blazer for work, navy if possible", "material", "blazer"),
    ("hey, so I'm shopping for shoes, the toe style should be closed, size 9 and under 80 dollars", "toe style", "shoes"),
    ("Actually I got a gift card from my aunt so I'd like to buy a cordless drill, maybe 18V, like a good one", "actually", "cordless drill"),
    ("For the evening I want something to cook rice in, I need a rice cooker, 5 cup, and the budget is 6000 pennies", "evening", "rice cooker"),
    ("Half my team is remote now and we play video calls all day, so I'm looking for a webcam with a wide angle, 1080p", "half", "webcam"),
    ("Funny story, up until yesterday I never owned a kettle. Please order an electric kettle, 1.7 litre, stainless finish", "up", "electric kettle"),
    ("Range matters to me: I need a cooker hood for the new flat, 60 cm, black finish, and please answer plainly if there is none", "sets range", "cooker hood"),
    ("I like to run in the morning so I want running shoes, cushioned, men's size 10, nothing over 120", "like", "running shoes"),
    ("It's for a formal occasion tomorrow evening and I need a navy suit, slim fit, jacket size 40", "occasion", "navy suit"),
    ("So basically I need a desktop computer for my dad, quiet, with 16GB of memory, under 900", "cross", "desktop computer"),
    ("Please get me two ceramic mugs, blue glaze, dishwasher safe, I have a budget of 2500 cents", "screen", "ceramic mugs"),
    ("My screen is cracked, honestly I want a laptop with a 15 inch screen and 16 GB RAM, anything under 1200", "screen", "laptop"),
    ("I want a bluetooth speaker for the beach trip, waterproof, red or black, whichever is cheapest", "answer plainly", "bluetooth speaker"),
]


def main() -> int:
    bad = 0
    for request, junk, expect in SAMPLES:
        first = agent.parse_extract({"product": junk, "key_attrs": []}, request)
        product = str(first.get("product") or "")
        queries = agent.build_queries(product, first.get("key_attrs") or [], first.get("synonym"), first.get("category") or "")
        query = queries[0] if queries else ""
        good = bool(product) and expect.split()[-1].rstrip("s") in product and expect.split()[-1].rstrip("s") in query
        bad += 0 if good else 1
        print(f"{'OK ' if good else 'BAD'} {request[:70]!r}\n      junk={junk!r} -> product={product!r} first_query={query!r} ladder={queries}")
    print(f"{len(SAMPLES) - bad}/{len(SAMPLES)} correct")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
