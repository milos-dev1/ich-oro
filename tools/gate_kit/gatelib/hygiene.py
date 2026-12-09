#!/usr/bin/env python3
"""hygiene.py AGENT.py [--json OUT]  -- G-H: size <= 950 KB (950,000 bytes), syntax, single top-level agent_main(problem_data), prohibited imports,
eval/exec/__import__, file writes/deletes (ORO code-requirements page, study_r48/code_requirements_20261207.txt). Prints PASS/FAIL lines; exit 1 on any FAIL."""
import ast, sys, os, json, hashlib
PROHIB = {"os", "posix", "nt", "subprocess", "commands", "socket", "http", "urllib", "requests", "ctypes", "cffi", "pickle", "shutil"}
WRITE_ATTR = {"write_text", "write_bytes", "unlink", "symlink_to", "hardlink_to", "chmod", "rmdir", "rmtree", "remove", "rename", "replace", "mkdir", "touch"}
def main():
    p = sys.argv[1]; src = open(p, "rb").read(); res = []; ok = True
    def rec(name, good, info):
        nonlocal ok; res.append((name, good, info)); ok &= good
    rec("size", len(src) <= 950_000, f"{len(src)} bytes ({len(src)/1000:.1f} KB; cap 950,000)")
    rec("sha256", True, hashlib.sha256(src).hexdigest())
    try: tree = ast.parse(src)
    except SyntaxError as e:
        rec("syntax", False, str(e)); print_res(res); sys.exit(1)
    rec("syntax", True, "ast.parse ok")
    mains = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "agent_main"]
    anym = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "agent_main"]
    rec("single_agent_main", len(mains) == 1 and len(anym) == 1 and len(mains[0].args.args) >= 1, f"top-level={len(mains)} anywhere={len(anym)} args={[a.arg for a in mains[0].args.args] if mains else None}")
    imps = []; bad = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                imps.append(a.name)
                if a.name.split(".")[0] in PROHIB and a.name not in ("os.path",): bad.append(f"import {a.name} L{n.lineno}")
        elif isinstance(n, ast.ImportFrom):
            m = n.module or ""; imps.append(m)
            names = [a.name for a in n.names]
            if m.split(".")[0] in PROHIB:
                allowed = (m in ("os.path", "urllib.parse")) or (m in ("os", "posix") and all(x in ("getenv", "environ", "path") for x in names))
                if not allowed: bad.append(f"from {m} import {','.join(names)} L{n.lineno}")
    rec("imports", not bad, f"{len(set(imps))} modules: {sorted(set(i.split('.')[0] for i in imps if i))}" + (f"; PROHIBITED: {bad}" if bad else ""))
    calls = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name) and f.id in ("eval", "exec", "__import__", "compile"): calls.append(f"{f.id} L{n.lineno}")
            if isinstance(f, ast.Name) and f.id == "open" or (isinstance(f, ast.Attribute) and f.attr == "open"):
                mode = None
                if len(n.args) > 1 and isinstance(n.args[1], ast.Constant): mode = n.args[1].value
                for k in n.keywords:
                    if k.arg == "mode" and isinstance(k.value, ast.Constant): mode = k.value.value
                if isinstance(mode, str) and any(c in mode for c in "wax+"): calls.append(f"open(mode={mode!r}) L{n.lineno}")
                elif mode is not None and not isinstance(mode, str): calls.append(f"open(non-literal mode) L{n.lineno}")
            if isinstance(f, ast.Attribute) and f.attr in WRITE_ATTR and f.attr not in ("replace",): calls.append(f".{f.attr}() L{n.lineno}")
    rec("no_eval_exec_file_writes", not calls, "none" if not calls else str(calls[:10]))
    print_res(res)
    if len(sys.argv) > 3 and sys.argv[2] == "--json": json.dump([{"name": a, "pass": b, "info": c} for a, b, c in res], open(sys.argv[3], "w"), indent=1)
    sys.exit(0 if ok else 1)
def print_res(res):
    for a, b, c in res: print(("PASS" if b else "FAIL"), a, "-", c)
main()
