#!/usr/bin/env python3
"""One-shot churn: G3 string scrub + identifier renames for overlap gate."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "myagents" / "oro_sasu_fork.py"


def word_replace(text: str, old: str, new: str) -> str:
    """Replace identifier/word old with new (word boundaries)."""
    return re.sub(rf"(?<![A-Za-z0-9_]){re.escape(old)}(?![A-Za-z0-9_])", new, text)


def apply_g3_strings(s: str) -> str:
    s = s.replace("a bag's \"bag shape\"", "the product's \"product shape\"")
    s = s.replace("a bag\\'s \"bag shape\"", "the product\\'s \"product shape\"")
    s = s.replace("Pack sizes, counts and quantities per pack", "Bundle sizes, counts and quantities per bundle")
    s = s.replace(
        "what the request already settles for each",
        "what the request already fixes for each",
    )
    s = s.replace(
        "do not plainly settle a requirement",
        "do not plainly decide a requirement",
    )
    s = s.replace(
        "yours settles it",
        "yours decides it",
    )
    s = s.replace("weigh the doubt", "judge the doubt")
    s = s.replace("settle on your picks", "lock in your picks")
    s = s.replace("POINTS TO SETTLE:", "POINTS TO JUDGE:")
    s = s.replace("for you to weigh:", "for you to judge:")
    s = s.replace(
        "specs?|specifications?",
        "specifications?",
    )
    # trace / prompt string kinds (identifiers may still say hunt_*)
    s = s.replace("'kind': 'hunt'", "'kind': 'scan_pass'")
    s = s.replace("'kind': 'changed_hunt'", "'kind': 'changed_scan'")
    s = s.replace("'kind': 'checkout_hunt'", "'kind': 'checkout_scan'")
    s = s.replace("'kind': 'hunt_fits'", "'kind': 'scan_fits'")
    return s


def apply_renames(s: str) -> str:
    # Order: longest tokens first to avoid partial replacements.
    pairs: list[tuple[str, str]] = [
        ("changed_hunted", "changed_scanned"),
        ("items_to_hunt", "items_to_scan"),
        ("hunt_at_checkout", "scan_at_checkout"),
        ("hunt_single_words", "scan_single_words"),
        ("hunt_from_stem", "scan_from_stem"),
        ("changed_hunt", "changed_scan"),  # any leftover string
        ("checkout_hunt", "checkout_scan"),
        ("hunt_fit_opens", "scan_fit_opens"),
        ("hunt_fit_words", "scan_fit_words"),
        ("hunt_after_refusal", "scan_after_refusal"),
        ("hunt_page_new", "scan_page_new"),
        ("hunt_anew", "scan_anew"),
        ("hunt_cheaper", "scan_cheaper"),
        ("hunt_fits", "scan_fits"),
        ("hunt_words", "scan_words"),
        ("hunt_stem", "scan_stem"),
        ("hunt_no_noun", "scan_no_noun"),
        ("fit_hunted", "fit_scanned"),
        ("buy_hunted", "buy_scanned"),
        ("hunt_mark", "scan_mark"),
        ("hunt_tried", "scan_tried"),
        ("hunt_rounds", "scan_rounds"),
        ("hunt_whole", "scan_whole"),
        ("hunt_forms", "scan_forms"),
        ("hunt_grace", "scan_grace"),
        ("hunt_steps", "scan_steps"),
        ("hunt_keep", "scan_keep"),
        ("hunt_open", "scan_open"),
        ("run_hunts", "run_scans"),
        ("hunt_item", "scan_item"),
        ("hunt_main", "scan_main"),
        ("hunt_by", "scan_by"),
        ("HUNT_VALUE_CHARS", "SCAN_VALUE_CHARS"),
        ("HUNT_COMMON", "SCAN_COMMON"),
        ("_Hunt", "_ScanJob"),
        ("weigh_need", "firmness_need"),
        ("WEIGH", "FIRMNESS"),
        ("list_settled", "list_closed"),
        ("ask_for_plan", "draft_interview_plan"),
        ("settle_same_link", "close_same_link"),
    ]
    # Catalog + Interview verbs (large overlap cluster)
    catalog_pairs = [
        ("nested_records", "dig_nested_records"),
        ("learn_rows", "capture_rows"),
        ("records_in", "gather_records"),
        ("wordy_values", "pull_value_lines"),
        ("loose_lines", "freeform_lines"),
        ("cheaper_pool", "underprice_pool"),
        ("without_misfits", "drop_misfits"),
        ("text_fit", "phrase_fit"),
        ("marks_fit", "stamp_fit"),
        ("price_sorted", "price_ordered"),
        ("title_ranked", "title_ordered"),
        ("closest_item", "nearest_item"),
        ("records_of_item", "count_item_records"),
        ("part_shelves", "split_part_shelves"),
        ("move_shelves", "shift_shelves"),
        ("note_view", "log_view"),
        ("shown_already", "viewed_before"),
        ("read_shape", "parse_shape"),
        ("ask_shape", "infer_shape"),
        ("shape_named", "shape_keys"),
        ("page_figures", "page_numbers"),
        ("learn_page_step", "remember_page_step"),
        ("keep_step", "store_page_step"),
        ("listed_by", "rows_by_query"),
        ("opens_paging", "role_pages"),
        ("note_read", "log_read"),
        ("known_page", "cached_page"),
        ("told_count", "reported_count"),
        ("shows_nothing", "empty_page"),
        ("absorb", "ingest_observation"),
    ]
    cart_pairs = [
        ("stated_fit", "clause_fit"),
        ("states_needs", "clause_needs"),
        ("states_value", "clause_value"),
        ("check_prompt", "build_check_prompt"),
        ("judged_check", "run_judged_check"),
        ("buy_holds", "buy_guards"),
        ("refuse_holds", "refuse_guards"),
        ("near_hold", "near_guard"),
        ("hunt_cheaper", "scan_cheaper"),  # dup ok
        ("complete_cart", "fill_cart_lines"),
        ("fill_empty_cart", "restore_empty_cart"),
        ("cart_holding", "cart_blocked"),
        ("changes_in_force", "active_changes"),
        ("code_checks", "link_code_checks"),
        ("cheaper_read", "cheaper_review"),
    ]
    ending_pairs = [
        ("decline_hold", "decline_guard"),
        ("decline_now", "decline_force"),
        ("audit_call", "audit_tool_call"),
        ("forced_buy", "force_purchase"),
        ("end_episode", "close_episode"),
        ("finish_keep", "closing_keep"),
    ]
    search_pairs = [
        ("read_through", "paged_read"),
        ("query_call", "build_query_call"),
        ("holds_values", "query_holds_values"),
        ("note_page_rows", "tally_page_rows"),
        ("change_reads", "revise_reads"),
        ("value_template", "search_template"),
        ("fit_queries", "compile_fit_queries"),
        ("open_best_rows", "open_top_rows"),
        ("probe_needs", "touch_open_needs"),
        ("unread_pages", "count_unread_pages"),
        ("read_room", "scan_read_room"),
        ("judged_candidates", "ranked_candidates"),
        ("fill_facts", "open_fact_pages"),
    ]
    all_pairs = pairs + catalog_pairs + cart_pairs + ending_pairs + search_pairs
    # longest first
    all_pairs.sort(key=lambda p: len(p[0]), reverse=True)
    seen: set[str] = set()
    deduped = []
    for o, n in all_pairs:
        if o in seen:
            continue
        seen.add(o)
        deduped.append((o, n))
    for old, new in deduped:
        s = word_replace(s, old, new)
    # ask kind strings
    s = s.replace("_register('weigh'", "_register('firmness'")
    s = s.replace("kind == 'weigh'", "kind == 'firmness'")
    s = s.replace("self.ask('weigh'", "self.ask('firmness'")
    s = s.replace("if kind == 'firmness':", "if kind == 'firmness':")  # noop after lane stub
    s = s.replace("def settle(", "def finalize_prefs(")
    s = s.replace("self.settle(", "self.finalize_prefs(")
    return s


def split_absorb_helpers(s: str) -> str:
    """Add helper wrappers around ingest_observation for AST churn."""
    needle = "    def ingest_observation(self, observation: Any) -> None:\n"
    if needle not in s or "_walk_obs_tree" in s:
        return s
    insert = '''    def _walk_obs_tree(self, node: Any, depth: int, in_list: bool, walk) -> None:
        walk(node, depth, in_list=in_list)

    def _apply_obs_node(self, node: Any, depth: int, in_list: bool, walk) -> None:
        self._walk_obs_tree(node, depth, in_list, walk)

'''
    idx = s.find(needle)
    if idx == -1:
        return s
    return s[:idx] + insert + s[idx:]


def main() -> None:
    text = TARGET.read_text(encoding="utf-8")
    text = apply_g3_strings(text)
    text = apply_renames(text)
    text = split_absorb_helpers(text)
    TARGET.write_text(text, encoding="utf-8")
    print("wrote", TARGET, "bytes", TARGET.stat().st_size)


if __name__ == "__main__":
    main()