#!/usr/bin/env python3
"""schema_call_audit.py - gate helper: replay every tool call in episode traces against a tools.json schema.
Flags what ORO's env would reject (missing required, empty required string/array, wrong type, enum miss,
min/max, maxItems, unknown args) plus identical consecutive repeats of a rejected call.
Usage: python3 schema_call_audit.py TOOLS.json TRACE.json [TRACE2 ...]   (feedback JSON, list or single, .gz ok)
Exit 1 if any violation (the upload gate requires 0)."""
import json, sys, gzip, collections
def load(p):
    b = open(p, 'rb').read()
    if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
    return json.loads(b)
def tools_of(p):
    t = load(p); t = t if isinstance(t, list) else t.get('tools', t)
    out = {}
    for x in t:
        f = x.get('function', x)
        out[f['name']] = f.get('input_schema') or f.get('parameters') or {'type': 'object', 'properties': {}}
    return out
TY = {'string': str, 'integer': int, 'number': (int, float), 'array': list, 'object': dict, 'boolean': bool}
def check(s, v, path, errs):
    t = s.get('type')
    if t and t in TY and (not isinstance(v, TY[t]) or (t in ('integer', 'number') and isinstance(v, bool))):
        errs.append(f'{path}: type {type(v).__name__} != {t}'); return
    if 'enum' in s and v not in s['enum']: errs.append(f'{path}: {v!r} not in enum')
    if t == 'string' and v.strip() == '': errs.append(f'{path}: empty string')
    if t in ('integer', 'number'):
        if 'minimum' in s and v < s['minimum']: errs.append(f'{path}: < minimum')
        if 'maximum' in s and v > s['maximum']: errs.append(f'{path}: > maximum')
    if t == 'array':
        if 'maxItems' in s and len(v) > s['maxItems']: errs.append(f'{path}: > maxItems {s["maxItems"]}')
        if not v and path.count('.') == 1: errs.append(f'{path}: empty array')
        for i, x in enumerate(v): check(s.get('items') or {}, x, f'{path}[{i}]', errs)
    if t == 'object' or 'properties' in s:
        props = s.get('properties') or {}
        for r in s.get('required') or []:
            if r not in v: errs.append(f'{path}.{r}: missing required')
        for k, x in v.items():
            if k not in props and s.get('additionalProperties') is False: errs.append(f'{path}.{k}: unknown arg')
            elif k in props: check(props[k], x, f'{path}.{k}', errs)
def episodes(o):
    if isinstance(o, dict):
        if 'interaction' in o: yield o; return
        for v in o.values(): yield from episodes(v)
    elif isinstance(o, list):
        for v in o: yield from episodes(v)
def main():
    tools = tools_of(sys.argv[1]); n = bad = rep = 0; kinds = collections.Counter(); unknown_tool = 0
    for p in sys.argv[2:]:
        for e in episodes(load(p)):
            prev = None
            for st in e['interaction']:
                for c in st.get('calls') or []:
                    n += 1; name = c.get('tool_name'); a = c.get('args') or {}
                    if name not in tools: unknown_tool += 1; continue
                    errs = []; check(dict(tools[name], type='object'), a, name, errs)
                    if errs: bad += 1; kinds.update(x.split(': ', 1)[1] if ': ' in x else x for x in errs)
                    sig = (name, json.dumps(a, sort_keys=True))
                    if errs and sig == prev: rep += 1
                    prev = sig
    print(f'calls {n}  schema-violating calls {bad}  repeated rejected calls {rep}  calls to unknown tools {unknown_tool}')
    for k, v in kinds.most_common(12): print(f'  {v:5}  {k}')
    sys.exit(1 if bad or unknown_tool else 0)
if __name__ == '__main__': main()
