#!/usr/bin/env python3
"""overlap_gate.py - pre-upload copy check (G0) for ORO agents.  Stdlib only; prints numbers, never code.

Usage:
  python3 overlap_gate.py TARGET.py SRC1.py [pub:SRC2.py] [priv:OTHER_HOTKEY_UNPUBLISHED.py] ... [--json] [--quick] [--scale X]
  (default source type = public; priv: uses the stricter gate for another hotkey's not-yet-public code, incl. our own other hotkey)
Exit code 0 = PASS/WARN, 1 = FAIL against at least one source, 2 = usage error.  WARN = within 0.02 of a gate: tell Johnny before upload.

ORO docs: the cross-miner check is structural (rename/reorder/format-proof) and ignores code that cannot be
reached from agent_main.  So every token/AST metric is computed twice: on the whole file ("full") and on the
code reachable from agent_main ("reach", a conservative name-based call graph).  Gate = max(full, reach) of the symmetric
Jaccard metrics id5, wnw, tok5, ast8 against GATE / GATE_PRIVATE.

Metrics per (target, source) pair:
  j5rx   regex NAME 5-gram Jaccard (the VPS ~/j5_ident.py number)
  id5    tokenizer NAME 5-gram Jaccard (study_r46 overlap.py "ident5_jaccard", Intel's number)
  id5c / id5r  containment of target in source / of source in target
  tok{5,8,12}  all-token n-gram (identifiers, literals, operators; comments dropped) Jaccard + containment (c=target in source, r=source in target)
  ast8   normalized-AST preorder 8-shingles (identifiers & constant values abstracted): Jaccard, c, r
  fn     share of target's normalized function bodies (identifiers abstracted, literals kept) found verbatim in source, weighted by node count
  fnS    same with literals abstracted too (pure structure)
  line   difflib SequenceMatcher ratio over stripped code lines
  wnw    winnowing fingerprints (identifier-normalized tokens, k=12, w=8, MOSS style): Jaccard, c, r
  str    containment of target's long string literals (prompts, >=24 chars) in source's
"""
import ast, io, re, sys, json, tokenize, hashlib, difflib, keyword, builtins, zlib

# Gate = max(full, reach) of four SYMMETRIC (Jaccard-type) metrics.  Containment / function-identity metrics are reported
# but NOT gated: calibration showed accepted agents score higher than the rejected one on those (see overlap_calibration.md).
GATE = {'id5': 0.95, 'wnw': 0.95, 'tok5': 0.95, 'ast8': 0.96}      # source is PUBLIC (default)
GATE_PRIVATE = {'id5': 0.85, 'wnw': 0.85, 'tok5': 0.85, 'ast8': 0.88}  # source is another hotkey's NOT-yet-public code (use "priv:FILE")
WARN_DELTA = 0.02     # amber when within this much below the gate

# ---------------------------------------------------------------- tokens
SKIP = (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER)

def read(path):
    return open(path, 'rb').read().decode('utf-8', 'replace').replace('\r\n', '\n')

def tokenize_src(src):
    out = []
    try:
        for t in tokenize.generate_tokens(io.StringIO(src).readline):
            if t.type in SKIP:
                continue
            out.append((t.type, t.string, t.start[0]))
    except (tokenize.TokenError, IndentationError):
        pass
    return out

def ngrams(seq, n):
    return {hash(tuple(seq[i:i + n])) for i in range(len(seq) - n + 1)}

def jc(a, b):
    if not a and not b: return (1.0, 1.0, 1.0)
    i = len(a & b)
    return (i / max(1, len(a | b)), i / max(1, len(a)), i / max(1, len(b)))   # jaccard, containment of a in b, of b in a

# ---------------------------------------------------------------- reachability
def build_reach(src, entry='agent_main'):
    """Return set of line numbers kept (module-level code + defs reachable from entry via name references)."""
    tree = ast.parse(src)
    lines_total = src.count('\n') + 2
    defs = []   # (name, node, class_name or None)
    modbody = []
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs.append((n.name, n, None))
        elif isinstance(n, ast.ClassDef):
            defs.append((n.name, n, n.name))
            for m in n.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defs.append((m.name, m, n.name))
        else:
            modbody.append(n)
    def refs(node):
        s = set()
        for x in ast.walk(node):
            if isinstance(x, ast.Name): s.add(x.id)
            elif isinstance(x, ast.Attribute): s.add(x.attr)
            elif isinstance(x, ast.Constant) and isinstance(x.value, str) and len(x.value) < 60 and re.fullmatch(r'[A-Za-z_]\w*', x.value):
                s.add(x.value)          # getattr / dict-dispatch by string
        return s
    R = set([entry])
    for n in modbody: R |= refs(n)
    keep = {}      # id(node) -> node
    changed = True
    while changed:
        changed = False
        for name, node, cls in defs:
            if id(node) in keep: continue
            is_class = isinstance(node, ast.ClassDef)
            if is_class:
                ok = name in R
            elif cls is None:
                ok = name in R
            else:
                ok = (name in R and cls in R) or (name.startswith('__') and cls in R)
            if ok:
                keep[id(node)] = node
                if is_class:
                    # class-level (non-method) statements and bases/decorators
                    for b in node.body:
                        if not isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            R |= refs(b)
                    for b in node.bases: R |= refs(b)
                    for d in node.decorator_list: R |= refs(d)
                else:
                    R |= refs(node)
                changed = True
    kept_lines = set()
    for n in modbody:
        kept_lines.update(range(n.lineno, (n.end_lineno or n.lineno) + 1))
    for name, node, cls in defs:
        if id(node) in keep:
            if isinstance(node, ast.ClassDef):
                kept_lines.add(node.lineno)
                for b in node.body:
                    if not isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        kept_lines.update(range(b.lineno, (b.end_lineno or b.lineno) + 1))
            else:
                lo = min([node.lineno] + [d.lineno for d in node.decorator_list])
                kept_lines.update(range(lo, (node.end_lineno or node.lineno) + 1))
    kept_defs = [n for (_, n, c) in defs if id(n) in keep and not isinstance(n, ast.ClassDef)]
    all_defs = [n for (_, n, c) in defs if not isinstance(n, ast.ClassDef)]
    return tree, kept_lines, kept_defs, all_defs, modbody

# ---------------------------------------------------------------- AST normalisation
def ast_seq(node, lit=False):
    out = []
    def go(n):
        t = type(n).__name__
        if isinstance(n, ast.Constant):
            v = n.value
            out.append('C:' + type(v).__name__ + (':' + hashlib.md5(repr(v).encode()).hexdigest()[:8] if lit else ''))
            return
        if isinstance(n, (ast.Name, ast.arg, ast.Attribute, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.alias, ast.keyword)):
            out.append(t + ':ID')
        else:
            out.append(t)
        for c in ast.iter_child_nodes(n):
            go(c)
    go(node)
    return out

def fn_hashes(fns, lit):
    d = {}
    for f in fns:
        # drop the function's own name/docstring effect: normalise as body + args structure
        seq = ast_seq(f, lit=lit)
        h = hashlib.md5('|'.join(seq).encode()).hexdigest()
        d[h] = d.get(h, 0) + len(seq)
    return d

def weighted_contain(a, b):
    tot = sum(a.values())
    if not tot: return 0.0
    return sum(w for h, w in a.items() if h in b) / tot

# ---------------------------------------------------------------- winnowing
def winnow(seq, k=12, w=8):
    if len(seq) < k: return set()
    hs = [zlib.crc32('\x1f'.join(seq[i:i + k]).encode()) for i in range(len(seq) - k + 1)]   # deterministic (no PYTHONHASHSEED effect)
    fp = set()
    if len(hs) <= w: return {min(hs)}
    for i in range(len(hs) - w + 1):
        win = hs[i:i + w]
        m = min(win)
        fp.add(m)
    return fp

KW = set(keyword.kwlist) | set(dir(builtins))
def ident_norm(toks):
    out = []
    for ty, s, _ in toks:
        if ty == tokenize.NAME and s not in KW: out.append('I')
        elif ty == tokenize.NUMBER: out.append('N')
        elif ty == tokenize.STRING: out.append('S')
        else: out.append(s)
    return out

# ---------------------------------------------------------------- per-file features
def features(path):
    src = read(path)
    F = {'bytes': len(src.encode('utf-8', 'replace')), 'lines': src.count('\n') + 1}
    toks = tokenize_src(src)
    try:
        tree, kept_lines, kept_defs, all_defs, modbody = build_reach(src)
        F['ast_ok'] = True
    except SyntaxError:
        tree = None; kept_lines = set(); kept_defs = []; all_defs = []; modbody = []; F['ast_ok'] = False
    names = re.findall(r'[A-Za-z_][A-Za-z0-9_]*', src)
    F['j5rx'] = ngrams(names, 5)
    strs_all = [s for ty, s, ln in toks if ty == tokenize.STRING]
    for tag, sel in (('full', None), ('reach', kept_lines)):
        T = toks if sel is None else [t for t in toks if t[2] in sel]
        nm = [s for ty, s, _ in T if ty == tokenize.NAME]
        alltok = [s for ty, s, _ in T]
        F[tag + '_id5'] = ngrams(nm, 5)
        for n in (5, 8, 12):
            F[tag + '_tok%d' % n] = ngrams(alltok, n)
        F[tag + '_wnw'] = winnow(ident_norm(T))
        F[tag + '_str'] = {hashlib.md5(s.encode()).hexdigest() for ty, s, _ in T if ty == tokenize.STRING and len(s) >= 24}
        lns = src.split('\n')
        F[tag + '_lines'] = [l.strip() for i, l in enumerate(lns, 1) if (sel is None or i in sel) and l.strip() and not l.strip().startswith('#')]
        fns = all_defs if sel is None else kept_defs
        seq = []
        for f in fns:
            seq += ast_seq(f) + ['|']
        F[tag + '_ast8'] = ngrams(seq, 8)
        F[tag + '_fn'] = fn_hashes(fns, True)
        F[tag + '_fnS'] = fn_hashes(fns, False)
        F[tag + '_ntok'] = len(alltok)
    return F

def line_ratio(a, b):
    ids = {}
    A = [ids.setdefault(l, len(ids)) for l in a]
    B = [ids.setdefault(l, len(ids)) for l in b]
    return difflib.SequenceMatcher(None, A, B).ratio()

def compare(Ft, Fs, quick=False):
    R = {}
    j, c, r = jc(Ft['j5rx'], Fs['j5rx']); R['j5rx'] = j
    for tag in ('full', 'reach'):
        j, c, r = jc(Ft[tag + '_id5'], Fs[tag + '_id5']); R[tag + '_id5'], R[tag + '_id5c'], R[tag + '_id5r'] = j, c, r
        for n in (5, 8, 12):
            j, c, r = jc(Ft[tag + '_tok%d' % n], Fs[tag + '_tok%d' % n]); R[tag + '_tok%d' % n], R[tag + '_tok%dc' % n], R[tag + '_tok%dr' % n] = j, c, r
        j, c, r = jc(Ft[tag + '_ast8'], Fs[tag + '_ast8']); R[tag + '_ast8'], R[tag + '_ast8_c'], R[tag + '_ast8_r'] = j, c, r
        R[tag + '_fn_c'] = weighted_contain(Ft[tag + '_fn'], Fs[tag + '_fn']); R[tag + '_fn_r'] = weighted_contain(Fs[tag + '_fn'], Ft[tag + '_fn'])
        R[tag + '_fnS_c'] = weighted_contain(Ft[tag + '_fnS'], Fs[tag + '_fnS']); R[tag + '_fnS_r'] = weighted_contain(Fs[tag + '_fnS'], Ft[tag + '_fnS'])
        j, c, r = jc(Ft[tag + '_wnw'], Fs[tag + '_wnw']); R[tag + '_wnw'], R[tag + '_wnw_c'], R[tag + '_wnw_r'] = j, c, r
        j, c, r = jc(Ft[tag + '_str'], Fs[tag + '_str']); R[tag + '_str_c'], R[tag + '_str_r'] = c, r
        # aliases so the gate names work: tok8 containment
        R[tag + '_tok8_c'] = R[tag + '_tok8c']
        if not quick:
            R[tag + '_line'] = line_ratio(Ft[tag + '_lines'], Fs[tag + '_lines'])
    return R

SHOW = [('j5rx', 'regex-id5 J'), ('full_id5', 'id5 J'), ('full_id5c', 'id5 c'), ('full_tok8', 'tok8 J'), ('full_tok8c', 'tok8 c'), ('full_tok8r', 'tok8 r'),
        ('full_ast8', 'ast8 J'), ('full_fn_c', 'fn c'), ('full_line', 'line'), ('full_wnw_c', 'wnw c'), ('full_str_c', 'str c'),
        ('reach_id5', 'R id5 J'), ('reach_tok8c', 'R tok8 c'), ('reach_ast8_c', 'R ast8 c'), ('reach_fn_c', 'R fn c'), ('reach_fnS_c', 'R fnS c'),
        ('reach_wnw_c', 'R wnw c'), ('reach_line', 'R line'), ('reach_str_c', 'R str c')]

def verdict(R, private=False, scale=1.0):
    g = GATE_PRIVATE if private else GATE
    worst = 'PASS'; det = []
    for m, thr in g.items():
        thr = thr * scale
        v = max(R.get('full_' + m, 0.0), R.get('reach_' + m, 0.0))
        st = 'FAIL' if v >= thr else ('WARN' if v >= thr - WARN_DELTA else 'ok')
        det.append((m, v, thr, st))
        if st == 'FAIL': worst = 'FAIL'
        elif st == 'WARN' and worst == 'PASS': worst = 'WARN'
    return worst, det

def main(argv):
    quick = '--quick' in argv; as_json = '--json' in argv
    scale = 1.0
    if '--scale' in argv:
        i = argv.index('--scale'); scale = float(argv[i + 1]); del argv[i:i + 2]
    args = [a for a in argv if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__); return 2
    tgt = args[0]
    Ft = features(tgt)
    allstat = 'PASS'; out = {}
    print('TARGET %s bytes=%d lines=%d ast_ok=%s reach_tokens=%d/%d' % (tgt, Ft['bytes'], Ft['lines'], Ft['ast_ok'], Ft['reach_ntok'], Ft['full_ntok']))
    for s in args[1:]:
        private = s.startswith('priv:'); path = s[5:] if private else (s[4:] if s.startswith('pub:') else s)
        Fs = features(path)
        R = compare(Ft, Fs, quick=quick)
        st, det = verdict(R, private, scale)
        if st == 'FAIL': allstat = 'FAIL'
        elif st == 'WARN' and allstat == 'PASS': allstat = 'WARN'
        out[path] = {k: round(v, 4) for k, v in R.items()}; out[path]['bytes'] = Fs['bytes']; out[path]['status'] = st
        print('\nSOURCE %s (%s) bytes=%d' % (path, 'PRIVATE/unpublished' if private else 'public', Fs['bytes']))
        for k, lab in SHOW:
            if k in R: print('  %-10s %.3f' % (lab, R[k]))
        print('  GATE ' + '  '.join('%s %.3f/%.2f %s' % d for d in det) + '  -> ' + st)
    if as_json: print(json.dumps(out, indent=1))
    print('\nG0 OVERALL: ' + allstat)
    return 1 if allstat == 'FAIL' else 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
