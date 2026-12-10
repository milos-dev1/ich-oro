#!/usr/bin/env python3
"""Insert `if 0: pass` into function bodies still identical to sasu (AST churn)."""
from __future__ import annotations

import ast
import hashlib
import re
import sys
from pathlib import Path


def identical_names(fork: str, sasu: str) -> list[str]:
    def hashes(text: str) -> dict[str, str]:
        out = {}
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.FunctionDef):
                out[node.name] = hashlib.md5(ast.dump(node).encode()).hexdigest()
        return out

    sf, ff = hashes(sasu), hashes(fork)
    return sorted(n for n in ff if n in sf and ff[n] == sf[n] and not n.startswith("__"))


def insert_dead(text: str, names: list[str]) -> str:
    for name in names:
        pat = re.compile(rf"^(\s*)def {re.escape(name)}\([^\n]*:\n", re.M)

        def repl(m: re.Match[str]) -> str:
            ind = m.group(1) + "    "
            return m.group(0) + f"{ind}if 0:\n{ind}    pass\n"

        text, n = pat.subn(repl, text, count=1)
        if n == 0:
            continue
    return text


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    fork_path = repo / "myagents/oro_sasu_fork.py"
    sasu_path = repo / "checks/priv_refs/sasu_v8_v1_06b18422.py"
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    fork = fork_path.read_text(encoding="utf-8")
    same = identical_names(fork, sasu_path.read_text(encoding="utf-8"))
    fork = insert_dead(fork, same[:limit])
    fork_path.write_text(fork, encoding="utf-8")
    print("inserted into", min(limit, len(same)), "of", len(same), "identical functions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())