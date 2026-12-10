#!/usr/bin/env python3
"""Rename NAME tokens only (never string contents)."""
from __future__ import annotations

import ast
import hashlib
import io
import sys
import tokenize
from pathlib import Path


def rename_src(src: str, mapping: dict[str, str]) -> str:
    out: list[tokenize.TokenInfo] = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.NAME and tok.string in mapping:
            out.append(tok._replace(string=mapping[tok.string]))
        else:
            out.append(tok)
    return tokenize.untokenize(out)


def identical_fn_names(fork: str, sasu: str) -> list[tuple[int, str]]:
    def fn_hashes(text):
        out = {}
        for n in ast.walk(ast.parse(text)):
            if isinstance(n, ast.FunctionDef):
                out[n.name] = hashlib.md5(ast.dump(n).encode()).hexdigest()
        return out

    sf, ff = fn_hashes(sasu), fn_hashes(fork)
    same = [n for n in ff if n in sf and ff[n] == sf[n] and not n.startswith("__")]
    sizes = []
    for n in ast.walk(ast.parse(sasu)):
        if isinstance(n, ast.FunctionDef) and n.name in same:
            sizes.append((len(ast.dump(n)), n.name))
    sizes.sort(reverse=True)
    return sizes


def main() -> int:
    path = Path(sys.argv[1])
    sasu_path = Path(sys.argv[2])
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 160
    skip = {
        "agent_main",
        "_register",
        "_shape",
        "_state",
        "run",
        "act",
        "ask",
        "step",
        "call",
        "wrap",
        "main",
        "read",
        "write",
        "open",
        "close",
        "load",
        "dump",
        "get",
        "set",
        "add",
        "walk",
        "guard",
        "within",
        "think",
        "work",
        "turns",
    }
    fork = path.read_text(encoding="utf-8")
    sizes = identical_fn_names(fork, sasu_path.read_text(encoding="utf-8"))
    mapping: dict[str, str] = {}
    for _, name in sizes:
        if len(mapping) >= limit:
            break
        if name in skip:
            continue
        mapping[name] = ("_sx" + name[1:]) if name.startswith("_") else ("sx_" + name)
    path.write_text(rename_src(fork, mapping), encoding="utf-8")
    print("mapped", len(mapping))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())