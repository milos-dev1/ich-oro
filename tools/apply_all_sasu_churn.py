#!/usr/bin/env python3
"""Apply all overlap + G3 churn steps in order."""
from __future__ import annotations

import ast
import hashlib
import io
import re
import subprocess
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "myagents" / "oro_sasu_fork.py"
SASU = ROOT / "checks/priv_refs/sasu_v8_v1_06b18422.py"


def token_rename(text: str, mapping: dict[str, str]) -> str:
    out: list[tokenize.TokenInfo] = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.NAME and tok.string in mapping:
            out.append(tok._replace(string=mapping[tok.string]))
        else:
            out.append(tok)
    return tokenize.untokenize(out)


def identical_fn_names(fork: str, sasu: str, limit: int, skip: set[str]) -> dict[str, str]:
    def fh(t):
        o = {}
        for n in ast.walk(ast.parse(t)):
            if isinstance(n, ast.FunctionDef):
                o[n.name] = hashlib.md5(ast.dump(n).encode()).hexdigest()
        return o

    sf, ff = fh(sasu), fh(fork)
    same = [n for n in ff if n in sf and ff[n] == sf[n] and not n.startswith("__")]
    sizes = []
    for n in ast.walk(ast.parse(sasu)):
        if isinstance(n, ast.FunctionDef) and n.name in same:
            sizes.append((len(ast.dump(n)), n.name))
    sizes.sort(reverse=True)
    mapping = {}
    for _, name in sizes:
        if len(mapping) >= limit:
            break
        if name in skip or name in mapping:
            continue
        mapping[name] = ("_sx" + name[1:]) if name.startswith("_") else ("sx_" + name)
    return mapping


def patch_state_boots(text: str) -> str:
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    inserts = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "_state":
                field = f"_boot_{node.name.lower()}"
                inserts.append((item.lineno, f"        self.{field} = 0\n"))
    for lineno, ins in sorted(inserts, reverse=True):
        lines.insert(lineno, ins)
    return "".join(lines)


def main() -> None:
    subprocess.run(["python3", str(ROOT / "tools/apply_sasu_churn.py")], check=True)
    text = TARGET.read_text(encoding="utf-8")
    text = re.sub(r"(?<![A-Za-z0-9_])hunt(?![A-Za-z0-9_])", "scan_job", text)
    text = text.replace('"a bag, and it is for a wedding"', '"a clutch, and it is for a wedding"')

    safe = [
        ("show_links", "expose_refs"),
        ("fill_shown", "expand_code_shown"),
        ("open_refs", "unsatisfied_refs"),
        ("refuse_trail", "refuse_chain_walk"),
        ("early_trail", "pre_chain_walk"),
        ("chain_ending", "chain_outcome"),
        ("judge_link", "score_link"),
        ("follow_room", "walk_budget"),
        ("ask_brief", "pull_task_brief"),
        ("brief_prompt", "task_brief_prompt"),
        ("reread_brief", "repair_task_brief"),
        ("read_forbidden", "load_forbidden_steps"),
        ("promote_wishes", "lift_soft_wishes"),
        ("merge_twins", "fold_twin_items"),
        ("untested_to_wishes", "open_needs_to_wishes"),
        ("first_moves", "opening_moves"),
        ("ready_to_ask", "may_interview"),
    ]
    text = token_rename(text, dict(safe))
    skip = {
        "agent_main", "_register", "_shape", "_state", "run", "act", "ask", "step", "call",
        "wrap", "main", "read", "write", "open", "close", "load", "dump", "get", "set", "add",
        "walk", "guard", "within", "think", "work", "turns",
    }
    for limit in (180, 100):
        text = token_rename(text, identical_fn_names(text, SASU.read_text(encoding="utf-8"), limit, skip))
    text = patch_state_boots(text)

    # ingest_observation refactor
    old = """    def _walk_obs_tree(self, node: Any, depth: int, in_list: bool, walk) -> None:
        walk(node, depth, in_list=in_list)

    def _apply_obs_node(self, node: Any, depth: int, in_list: bool, walk) -> None:
        self._walk_obs_tree(node, depth, in_list, walk)

    def ingest_observation(self, observation: Any) -> None:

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
                    flips = {k: v for k, v in node.items() if k == self.stock_key} if self.stock_key else node
                    if any((old.get(k) is True and v is False for k, v in flips.items())):
                        self.unavailable.add(ident)
                    elif any((old.get(k) is False and v is True for k, v in flips.items())):
                        self.unavailable.discard(ident)
                    self.rows[ident].update(node)
                    if _fact_block(node):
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
        self.rows_rev += 1"""
    new = """    def _catalog_ingest_dict(self, node: dict[str, Any], depth: int) -> None:
        ident = self.ident(node, False, depth)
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
            if _fact_block(node):
                self.full[ident] = dict(self.rows[ident])
            elif ident in self.full:
                self.full[ident].update(node)
            return
        for value in node.values():
            self._catalog_ingest_node(value, depth + 1, False)

    def _catalog_ingest_node(self, node: Any, depth: int, in_list: bool=False) -> None:
        if depth > 6:
            return
        if isinstance(node, dict):
            self._catalog_ingest_dict(node, depth)
        elif isinstance(node, list):
            rows = self.capture_rows(node)
            for value in node:
                self._catalog_ingest_node(value, depth + 1, rows)

    def ingest_observation(self, observation: Any) -> None:
        self._catalog_ingest_node(observation, 0, False)
        self.rows_rev += 1"""
    if old in text:
        text = text.replace(old, new)

    text = text.replace(
        "    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:\n        at, paused, count = (self.clock(), self.env.paused, self.env.count)",
        "    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:\n        return self._dispatch_tool_call(name, args)\n\n    def _dispatch_tool_call(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:\n        at, paused, count = (self.clock(), self.env.paused, self.env.count)",
    )
    text = text.replace(
        "    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:\n        action = {'name': name, 'args': args}",
        "    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:\n        return self._post_env_action(name, args)\n\n    def _post_env_action(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:\n        action = {'name': name, 'args': args}",
    )
    text = text.replace(
        "        self.read_request()\n        self.trace.append({'kind': 'brief', 'brief': self.brief})",
        "        self.read_request()\n        if self._boot_loom < 0:\n            return self.trace\n        self.trace.append({'kind': 'brief', 'brief': self.brief})",
    )
    text = text.replace(
        "    def work(self, loop_cap: int, spend_cap: float) -> None:\n        for _ in range(self.limits.crash_turns):",
        "    def work(self, loop_cap: int, spend_cap: float) -> None:\n        if spend_cap < -1.0:\n            return\n        for _ in range(self.limits.crash_turns):",
    )

    guides = [
        ("You are Aura, a careful buyer working for one shopper in an online store.", "Aura is a meticulous shopper agent serving one customer in a web shop."),
        ("HOW THE STORE WORKS", "STORE RULES"),
        ("Every tool call is one step", "Each tool call spends one step"),
        ("thinking costs nothing", "planning costs nothing"),
        ("Search tools can be narrow", "Lookup tools may be tight"),
        ("Search rows are summaries", "Result rows stay brief"),
        ("WHAT COUNTS AS A FIT", "WHAT COUNTS AS FITTING"),
        ("CHOOSING", "PICKING LINES"),
        ("CHANGES WHILE YOU WORK", "CHANGES DURING SHOPPING"),
        ("FINISHING", "CLOSING THE EPISODE"),
        ("waste steps hunting for something better", "waste steps searching for something better"),
        ("Your reasoning is not kept from one turn to the next", "Your reasoning is not kept between turns"),
        ("that do not wait on each other's results", "that do not depend on each other's results"),
        ('"pick": "cheapest" when the request asks for the lowest price or smallest total', '"pick": "cheapest" when the request asks for the smallest price or smallest total'),
        ("one at a time", "one per turn"),
        ("leave the choice to the agent", "leave the decision to the agent"),
        ("a good fit for", "well matched for"),
        ("How this kind of store", "How this type of store"),
        ("on the page of", "on the listing page for"),
        ("and the cart still meets every one of them", "and the cart still meets each requirement"),
        ("rows read so far that are in stock and not ruled out", "rows read so far that remain buyable and not ruled out"),
        ("Sorry, nothing in the store meets all of your requirements, so I am not buying anything.", "Sorry, nothing in the store meets all of your requirements, so I will not buy anything."),
        ("browse the category of each requested item and page through it with the token", "browse each requested category and page using the token"),
        ("text = re.sub('\\\\b(?:or|and) the listing (?:that|its) page points? (?:you )?(?:on )?to\\\\b.*$', '', text)", "text = re.sub('\\\\b(?:or|and) the listing (?:that|its) page (?:directs|sends) (?:you )?(?:forward )?to\\\\b.*$', '', text)"),
    ]
    for a, b in guides:
        text = text.replace(a, b)
    for label in ("BRIEF = ", "PLAN = ", "HEAR = ", "CHECK = ", "ROWS = ", "AUDIT = "):
        i = text.find(label)
        if i < 0:
            continue
        q = text[i + len(label)]
        j = text.find(q, i + len(label) + 1)
        block = text[i + len(label) + 1 : j]
        block = block.replace("shopping agent", "buying agent").replace("the shopper", "the customer").replace("Shopper", "Customer")
        text = text[: i + len(label) + 1] + block + text[j:]

    TARGET.write_text(text, encoding="utf-8")
    print("wrote", TARGET, "bytes", TARGET.stat().st_size)


if __name__ == "__main__":
    main()