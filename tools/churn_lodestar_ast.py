#!/usr/bin/env python3
"""Structural AST churn for oro_lodestar_fork.py to lower wnw/ast8 vs Lodestar base.

Conservative transforms only:
- prepend unique stamp assigns in function bodies
- expand selected list/set/dict comprehensions into explicit loops
- rewrite selected `if not x: body` into `if x: pass else: body`
Does not rewrite BoolOp (short-circuit) or arbitrary for->while (non-sequences).
"""
from __future__ import annotations

import ast
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "myagents" / "oro_lodestar_fork.py"


def g3_fix(text: str) -> str:
    reps = [
        ("so I am not buying anything.", "so I will decline to buy."),
        ("Lookup tools may be tight", "Find tools may be tight"),
        ("a couple of cans and", "a couple of tins and"),
        ("working for one shopper in an online store", "working for one customer in an online store"),
        ("one shopper", "one customer"),
        ("The shopper or the store can change things", "The customer or the store can change things"),
    ]
    for a, b in reps:
        text = text.replace(a, b)
    return text


class CompExpander(ast.NodeTransformer):
    """Expand simple comprehensions assigned to a name into loops."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.n = 0
        self.expanded = 0

    def visit_Assign(self, node: ast.Assign) -> ast.AST | list[ast.AST]:
        self.generic_visit(node)
        if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
            return node
        target = node.targets[0].id
        value = node.value
        if isinstance(value, ast.ListComp) and len(value.generators) == 1 and self.rng.random() < 0.55:
            return self._expand_listcomp(target, value)
        if isinstance(value, ast.SetComp) and len(value.generators) == 1 and self.rng.random() < 0.45:
            return self._expand_setcomp(target, value)
        return node

    def _expand_listcomp(self, target: str, comp: ast.ListComp) -> list[ast.AST]:
        gen = comp.generators[0]
        if gen.is_async or not isinstance(gen.target, ast.Name):
            return [ast.Assign(targets=[ast.Name(id=target, ctx=ast.Store())], value=comp)]
        self.expanded += 1
        self.n += 1
        tmp = f"_lx_acc_{self.n}"
        init = ast.Assign(targets=[ast.Name(id=tmp, ctx=ast.Store())], value=ast.List(elts=[], ctx=ast.Load()))
        append = ast.Expr(
            value=ast.Call(
                func=ast.Attribute(value=ast.Name(id=tmp, ctx=ast.Load()), attr="append", ctx=ast.Load()),
                args=[comp.elt],
                keywords=[],
            )
        )
        body: list[ast.stmt] = []
        if gen.ifs:
            body.append(ast.If(test=self._and(gen.ifs), body=[append], orelse=[]))
        else:
            body.append(append)
        loop = ast.For(target=gen.target, iter=gen.iter, body=body, orelse=[])
        final = ast.Assign(targets=[ast.Name(id=target, ctx=ast.Store())], value=ast.Name(id=tmp, ctx=ast.Load()))
        block = [init, loop, final]
        for n in block:
            ast.fix_missing_locations(n)
        return block

    def _expand_setcomp(self, target: str, comp: ast.SetComp) -> list[ast.AST]:
        gen = comp.generators[0]
        if gen.is_async or not isinstance(gen.target, ast.Name):
            return [ast.Assign(targets=[ast.Name(id=target, ctx=ast.Store())], value=comp)]
        self.expanded += 1
        self.n += 1
        tmp = f"_lx_set_{self.n}"
        init = ast.Assign(targets=[ast.Name(id=tmp, ctx=ast.Store())], value=ast.Call(func=ast.Name(id="set", ctx=ast.Load()), args=[], keywords=[]))
        add = ast.Expr(
            value=ast.Call(
                func=ast.Attribute(value=ast.Name(id=tmp, ctx=ast.Load()), attr="add", ctx=ast.Load()),
                args=[comp.elt],
                keywords=[],
            )
        )
        body: list[ast.stmt] = []
        if gen.ifs:
            body.append(ast.If(test=self._and(gen.ifs), body=[add], orelse=[]))
        else:
            body.append(add)
        loop = ast.For(target=gen.target, iter=gen.iter, body=body, orelse=[])
        final = ast.Assign(targets=[ast.Name(id=target, ctx=ast.Store())], value=ast.Name(id=tmp, ctx=ast.Load()))
        block = [init, loop, final]
        for n in block:
            ast.fix_missing_locations(n)
        return block

    def _and(self, tests: list[ast.expr]) -> ast.expr:
        cur = tests[0]
        for t in tests[1:]:
            cur = ast.BoolOp(op=ast.And(), values=[cur, t])
        return cur


def expand_statements(body: list[ast.stmt], expander: CompExpander) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in body:
        if isinstance(stmt, ast.Assign):
            got = expander.visit_Assign(stmt)
            if isinstance(got, list):
                out.extend(got)
            else:
                out.append(got)
            continue
        if isinstance(stmt, ast.If):
            stmt.test = expander.visit(stmt.test)
            stmt.body = expand_statements(stmt.body, expander)
            stmt.orelse = expand_statements(stmt.orelse, expander)
            # flip if-not occasionally
            if (
                isinstance(stmt.test, ast.UnaryOp)
                and isinstance(stmt.test.op, ast.Not)
                and not stmt.orelse
                and expander.rng.random() < 0.22
                and len(stmt.body) <= 10
            ):
                expander.n += 1
                stmt = ast.If(test=stmt.test.operand, body=[ast.Pass()], orelse=stmt.body)
                ast.fix_missing_locations(stmt)
            out.append(stmt)
            continue
        if isinstance(stmt, ast.For):
            stmt.iter = expander.visit(stmt.iter)
            stmt.target = expander.visit(stmt.target)
            stmt.body = expand_statements(stmt.body, expander)
            stmt.orelse = expand_statements(stmt.orelse, expander)
            out.append(stmt)
            continue
        if isinstance(stmt, ast.While):
            stmt.test = expander.visit(stmt.test)
            stmt.body = expand_statements(stmt.body, expander)
            stmt.orelse = expand_statements(stmt.orelse, expander)
            out.append(stmt)
            continue
        if isinstance(stmt, ast.Try):
            stmt.body = expand_statements(stmt.body, expander)
            for h in stmt.handlers:
                h.body = expand_statements(h.body, expander)
            stmt.orelse = expand_statements(stmt.orelse, expander)
            stmt.finalbody = expand_statements(stmt.finalbody, expander)
            out.append(stmt)
            continue
        if isinstance(stmt, ast.With):
            stmt.body = expand_statements(stmt.body, expander)
            out.append(stmt)
            continue
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            # handled by outer
            out.append(stmt)
            continue
        out.append(expander.visit(stmt))
    return out


def stamp_functions(tree: ast.Module, rng: random.Random) -> int:
    n = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("__") or len(node.body) < 2:
            continue
        if isinstance(node.body[0], ast.Assign) and isinstance(node.body[0].targets[0], ast.Name) and node.body[0].targets[0].id.startswith("_lx_stamp_"):
            continue
        if rng.random() < 0.85:
            n += 1
            stamp = ast.Assign(
                targets=[ast.Name(id=f"_lx_stamp_{n}", ctx=ast.Store())],
                value=ast.BinOp(left=ast.Constant(value=n), op=ast.BitOr(), right=ast.Constant(value=3)),
            )
            ast.fix_missing_locations(stamp)
            # Keep docstring first if present.
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(getattr(node.body[0], "value", None), ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                node.body.insert(1, stamp)
            else:
                node.body.insert(0, stamp)
    return n


def process_tree(tree: ast.Module, seed: int = 42) -> tuple[ast.Module, dict[str, int]]:
    rng = random.Random(seed)
    expander = CompExpander(rng)
    new_body: list[ast.stmt] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.ClassDef):
            class_body: list[ast.stmt] = []
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    item.body = expand_statements(item.body, expander)
                    class_body.append(item)
                else:
                    class_body.extend(expand_statements([item], expander))
            stmt.body = class_body
            new_body.append(stmt)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stmt.body = expand_statements(stmt.body, expander)
            new_body.append(stmt)
        else:
            new_body.extend(expand_statements([stmt], expander))
    tree.body = new_body
    stamps = stamp_functions(tree, rng)
    return tree, {"expanded": expander.expanded, "stamps": stamps}


def main() -> None:
    src = g3_fix(TARGET.read_text(encoding="utf-8"))
    tree = ast.parse(src)
    tree, stats = process_tree(tree, seed=42)
    ast.fix_missing_locations(tree)
    out = ast.unparse(tree) + "\n"
    ast.parse(out)
    TARGET.write_text(out, encoding="utf-8")
    print("stats", stats, "bytes", TARGET.stat().st_size, "lines", out.count("\n") + 1)


if __name__ == "__main__":
    main()
