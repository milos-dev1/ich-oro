#!/usr/bin/env python3
"""liveness_static.py AGENT.py: list every ProxyClient(...) construction with its max_retries; FAIL if any is < 1 (ProxyClient loops `for i in range(max_retries)`, so 0 = zero requests).
A max_retries that is not an int literal is reported UNKNOWN (counted as a warning, not a failure; the runtime probe decides). Exit 1 on any max_retries < 1."""
import ast, sys
tree = ast.parse(open(sys.argv[1], "rb").read()); consts = {}
for n in ast.walk(tree):
    if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Constant): consts[n.targets[0].id] = n.value.value
bad = 0; n_found = 0
for n in ast.walk(tree):
    if isinstance(n, ast.Call) and ((isinstance(n.func, ast.Name) and n.func.id == "ProxyClient") or (isinstance(n.func, ast.Attribute) and n.func.attr == "ProxyClient")):
        n_found += 1; kw = {k.arg: k.value for k in n.keywords}; v = kw.get("max_retries"); status = "OK"
        if v is None: val = "default(3)"
        elif isinstance(v, ast.Constant): val = v.value
        elif isinstance(v, ast.Name) and v.id in consts: val = consts[v.id]
        else: val = "UNKNOWN"; status = "WARN"
        if isinstance(val, (int, float)) and not isinstance(val, bool) and val < 1: status = "FAIL"; bad += 1
        print(f"{status} ProxyClient(...) L{n.lineno} max_retries={val} timeout={ast.unparse(kw['timeout']) if 'timeout' in kw else 'default'}")
print(f"clients constructed statically: {n_found}; max_retries<1: {bad}")
sys.exit(1 if bad or n_found == 0 else 0)
