#!/usr/bin/env python3
"""G3 suite-content gate (offline, read-only). PORTABLE KIT COPY: the reference corpus is built from old public race material only (see corpus/).

Checks an agent file against ORO's "No suite-specific content" integrity rule:
every string constant and docstring (f-string parts included) is word-normalised
and n-gram matched (>= N words, default 4) against task texts, shopper replies
and catalog titles we hold. It also flags single tokens taken from race tool
names (camelCase / snake_case split), minus a generic allowlist.

Usage:
  python3 suite_content_gate.py TARGET.py [TARGET2.py ...] [--n 4] [--comments]
                                [--rebuild] [--json OUT] [--quiet]
Severity (calibrated Dec 7 2026 against Wren v3, which ORO accepted; see
reject_diag in study_r48):
  NGRAM  FAIL  span >= FAIL_LEN (7) words copied from task text / replies / titles
         WARN  span 4-6 words (Wren v3 has 17 of these, max 6, all generic phrasing)
  UNIT   FAIL  a literal collection holding >= 4 unit spellings (inch, cm, gb, kg, ghz ...)
  ATTR   WARN  a literal collection where >= 50% of words are catalog attribute names
  TOOL   FAIL  a vocabulary table of race tool-name words: a string constant or a
               literal set/list/tuple/dict-keys of strings where >= 25% of the words
               are tool tokens, with >= 2 distinct tool tokens when it is a word list
               (collection literal, or <= 12 words with no function words) or >= 3
               otherwise (prose)
         WARN  any other single tool-name token in a string (generic English in prompts)
Exit 1 on any FAIL (or on any hit at all with --strict). Comment hits are report-only.
"""
import argparse, ast, glob, io, json, os, pickle, re, sys, tokenize, collections, tarfile

HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(HERE)
CACHE = os.environ.get("GATE_G3_CACHE") or os.path.join(KIT, ".cache", "g3_corpus_cache.pkl")
# PORTABLE KIT corpus (no qualifying-suite / r48q30 text anywhere): old public race task texts + shopper replies + race tool names (corpus/old_race_texts.json.gz),
# catalog titles/attribute names from the shipped catalog, tool names from the shipped real schemas (incl. s160) plus the tool-name list of the earlier gate corpus (names only).
TEXTS = os.path.join(HERE, "corpus", "old_race_texts.json.gz")
CATALOG_GZ = os.path.join(KIT, "data", "packs", "shared", "catalog.jsonl.gz")
LAYOUT_TOOLS = sorted(glob.glob(os.path.join(KIT, "data", "schemas", "*.json")))   # real tool schemas only (r42 r45 r46 s160 syn)
FAIL_LEN = 7
# Reference list for the gate only (never put this in an agent): unit spellings that
# ORO's "No fixed unit or attribute lookup tables" rule names explicitly.
UNIT_REF = set("""inch inches in cm mm m km ft feet foot yd gb mb tb kb gib mib kg g gram grams lb lbs
pound pounds oz ounce ounces ml l liter litre liters litres ghz mhz hz khz w kw watt watts v volt
volts mah ah wh kwh rpm dpi ppi fps mp px pcs pack""".split())
UNIT_FAIL = 4
TABLE_MIN, TABLE_DENSITY = 3, 0.25
MAX_FILE = 40 * 1024 * 1024
MSG_TOOL = re.compile(r"say|talk|buyer|shopper|client|customer|ask|message|chat|tell|speak|reply|contact", re.I)

# Tool-name tokens that are ordinary, generic shopping/programming words (allowed).
ALLOW = set("""
search find add cart buy checkout order decline product products price item items query id ids
quantity qty list listing listings detail details show view get set put remove page next total
summary request end close submit confirm open read info text free for of to my the a in on by
all with remaining balance count compare contents ask message
shopper customer buyer client user contact say talk tell give keep hold full write review offer
options selection purchase task match
""".split())   # second line: generic role/verb words that accepted public agents use freely
FUNCTION_WORDS = set("""a an the of for with and or to in on at by from into onto is are be been was were
it its this that these those i me my we our you your he she they them his her their do does did not no
yes if then than so as but any some all each one what which who when where how much many more most
less least up down out over under about just only very can could would should will may might must
have has had there here""".split())

def words(s):
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", str(s).lower())

def grams(ws, n):
    return {" ".join(ws[i:i + n]) for i in range(len(ws) - n + 1)}

def split_ident(name):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(name))
    return [w.lower() for w in re.split(r"[^A-Za-z0-9]+", s) if w]

def _walk_strings(x, out):
    if isinstance(x, str):
        out.append(x)
    elif isinstance(x, dict):
        for v in x.values():
            _walk_strings(v, out)
    elif isinstance(x, list):
        for v in x:
            _walk_strings(v, out)

def build_corpus(n):
    import gzip
    texts = collections.defaultdict(list)   # kind -> list of strings
    attr_count = collections.Counter()
    tools = set()
    raw = json.load(gzip.open(TEXTS, "rt"))
    texts["task"].extend(raw["tasks"]); texts["reply"].extend(raw["replies"]); tools.update(raw["tools"])
    for line in gzip.open(CATALOG_GZ, "rt", encoding="utf-8", errors="ignore"):
        try:
            row = json.loads(line)
        except Exception:
            continue
        for k in (row.get("facts") or {}):
            attr_count[str(k).lower()] += 1
        title = row.get("title") or row.get("name")
        if title:
            texts["title"].append(title)
    for f in LAYOUT_TOOLS:
        d = json.load(open(f))
        for t in (d if isinstance(d, list) else d.get("tools", [])):
            if t.get("name"):
                tools.add(t["name"])
    nfb = 0
    gram_src = {}
    for kind, lst in texts.items():
        for s in lst:
            for gr in grams(words(s), n):
                gram_src.setdefault(gr, kind)
    tool_tokens = set()
    for t in tools:
        tool_tokens.update(split_ident(t))
    tool_tokens = {t for t in tool_tokens if len(t) > 2 and t not in ALLOW}
    stats = {k: len(v) for k, v in texts.items()}
    stats.update(feedback_files=nfb, tool_names=len(tools), grams=len(gram_src), n=n)
    attr_keys = {w for k, c in attr_count.items() if c >= 50 for w in words(k) if len(w) > 2} - FUNCTION_WORDS - ALLOW
    stats["attr_keys"] = len(attr_keys)
    return {"grams": gram_src, "tools": sorted(tools), "tool_tokens": tool_tokens, "attr_keys": attr_keys, "stats": stats}

def load_corpus(n, rebuild):
    if not rebuild and os.path.exists(CACHE):
        c = pickle.load(open(CACHE, "rb"))
        if c["stats"]["n"] == n:
            return c
    c = build_corpus(n)
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        pickle.dump(c, open(CACHE, "wb"))
    except OSError:
        pass
    return c

def string_constants(src):
    tree = ast.parse(src)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            v = node.value.decode("utf-8", "ignore") if isinstance(node.value, bytes) else node.value
            out.append((node.lineno, v))
    return out

def string_collections(src):
    """Literal set/list/tuple (also inside frozenset()/set()) and dict keys made of strings."""
    out = []
    for node in ast.walk(ast.parse(src)):
        elts = None
        if isinstance(node, (ast.Set, ast.List, ast.Tuple)):
            elts = node.elts
        elif isinstance(node, ast.Dict):
            elts = [k for k in node.keys if k is not None]
        if elts and len(elts) >= 2 and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in elts):
            out.append((node.lineno, " ".join(e.value for e in elts)))
    return out

def is_table(sw, tt, collection):
    hits = {w for w in sw if w in tt}
    if not sw:
        return False
    listlike = collection or (len(sw) <= 12 and not (set(sw) & FUNCTION_WORDS))
    need = 2 if listlike else 3
    return len(hits) >= need and sum(w in tt for w in sw) >= TABLE_DENSITY * len(sw)

def comments(src):
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            out.append((tok.start[0], tok.string.lstrip("#")))
    return out

def match_spans(ws, gram_src, n):
    hit = [" ".join(ws[i:i + n]) in gram_src for i in range(len(ws) - n + 1)]
    spans, i = [], 0
    while i < len(hit):
        if hit[i]:
            j = i
            while j + 1 < len(hit) and hit[j + 1]:
                j += 1
            spans.append((i, j + n))
            i = j + 1
        else:
            i += 1
    return spans

def check(path, corpus, n, with_comments):
    src = open(path, encoding="utf-8").read()
    gs, tt = corpus["grams"], corpus["tool_tokens"]
    res = {"file": path, "ngram": [], "tool": [], "comment_ngram": []}
    for ln, s in string_constants(src):
        ws = words(s)
        for a, b in match_spans(ws, gs, n):
            span = ws[a:b]
            if set(span) <= FUNCTION_WORDS:
                continue
            res["ngram"].append({"line": ln, "len": b - a, "text": " ".join(span),
                                 "src": gs[" ".join(span[:n])], "sev": "FAIL" if b - a >= FAIL_LEN else "WARN"})
        sw = words(s)
        toks = set(sw) | {w for w in split_ident(s) if len(w) > 2}
        found = sorted(toks & tt)
        table = is_table(sw, tt, False)
        for t in found:
            res["tool"].append({"line": ln, "token": t, "string": s[:80], "sev": "FAIL" if table else "WARN"})
    res["unit"] = []; res["attr"] = []
    akeys = corpus.get("attr_keys", set())
    for ln, s in string_collections(src):
        elems = s.split(" ")
        units = sorted({e for e in words(s) if e in UNIT_REF})
        if len(units) >= UNIT_FAIL:
            res["unit"].append({"line": ln, "units": units, "sev": "FAIL"})
        attrs = sorted({e for e in words(s) if e in akeys})
        if len(attrs) >= 4 and len(attrs) >= 0.5 * max(1, len(set(words(s)))):
            res["attr"].append({"line": ln, "attrs": attrs[:12], "sev": "WARN"})
    for ln, s in string_collections(src):
        sw = words(s)
        if is_table(sw, tt, True):
            for t in sorted(set(sw) & tt):
                res["tool"].append({"line": ln, "token": t, "string": s[:80], "sev": "FAIL"})
    if with_comments:
        for ln, s in comments(src):
            ws = words(s)
            for a, b in match_spans(ws, gs, n):
                span = ws[a:b]
                if set(span) <= FUNCTION_WORDS:
                    continue
                res["comment_ngram"].append({"line": ln, "len": b - a, "text": " ".join(span),
                                             "src": gs[" ".join(span[:n])]})
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+")
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--comments", action="store_true", help="also report comment hits (report-only)")
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--strict", action="store_true", help="fail on any hit, including WARN")
    a = ap.parse_args()
    corpus = load_corpus(a.n, a.rebuild)
    print("CORPUS", json.dumps(corpus["stats"]))
    print("TOOL_TOKENS", len(corpus["tool_tokens"]), " ".join(sorted(corpus["tool_tokens"])))
    fail = False
    allres = []
    for t in a.targets:
        r = check(t, corpus, a.n, a.comments)
        allres.append(r)
        print(f"\nTARGET {t}")
        nf = sum(h["sev"] == "FAIL" for h in r["ngram"]); tf = sum(h["sev"] == "FAIL" for h in r["tool"])
        uf = len(r["unit"])
        print(f"  UNIT tables (FAIL): {[(h['line'], h['units']) for h in r['unit']]}")
        print(f"  ATTR-name lists (WARN, review: listing-detail skip lists are allowed): {[(h['line'], h['attrs']) for h in r['attr']]}")
        print(f"  FAIL: ngram={nf} tool_table={tf}  |  WARN: ngram={len(r['ngram'])-nf} tool={len(r['tool'])-tf}")
        print(f"  ngram_hits={len(r['ngram'])} tool_token_hits={len(r['tool'])} "
              f"distinct_tool_tokens={len({h['token'] for h in r['tool']})}"
              + (f" comment_ngram_hits={len(r['comment_ngram'])} (report-only)" if a.comments else ""))
        if not a.quiet:
            for h in sorted(r["ngram"], key=lambda h: (-h["len"], h["line"])):
                print(f"  {h['sev']} NGRAM L{h['line']} len={h['len']} [{h['src']}] {h['text'][:160]}")
            byt = collections.defaultdict(list)
            for h in r["tool"]:
                byt[(h["sev"], h["token"])].append(h["line"])
            for (sev, tok), lns in sorted(byt.items()):
                print(f"  {sev} TOOL {tok}: lines {sorted(set(lns))[:12]}")
            for h in r["comment_ngram"]:
                print(f"  COMMENT L{h['line']} len={h['len']} [{h['src']}] {h['text'][:160]}")
        strict = bool(r["ngram"] or r["tool"]) if a.strict else bool(nf or tf or uf)
        print(f"  G3 {'FAIL' if strict else 'PASS'}")
        fail |= strict
    if a.json:
        json.dump(allres, open(a.json, "w"), indent=1)
    sys.exit(1 if fail else 0)

if __name__ == "__main__":
    main()
