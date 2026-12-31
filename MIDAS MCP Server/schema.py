"""Keys, types and allowed text values of every API table, taken from the official manual pages (schemas.json).
python schema.py articles.json   rebuilds schemas.json from downloaded pages."""
import json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); FILE = os.path.join(HERE, 'schemas.json')
TYPE = r'(string|integer|number|real|boolean|array|object|int|bool)'
WORDS = {'description', 'type', 'properties', 'items', 'enum', 'required', 'oneOf', 'anyOf', 'allOf', 'default', 'title', 'minimum', 'maximum', 'const', 'additionalProperties', 'minItems', 'maxItems', '$schema', 'patternProperties', 'if', 'then', 'else', 'not', 'format', 'pattern', 'definitions', '$ref', 'message', 'examples'}
SAME = {'real': 'number', 'int': 'integer', 'bool': 'boolean'}

def parse(text):
    """{key: [types, allowed values]} of one manual page in plain text"""
    t = re.sub(r'\s+', ' ', text); o = {}; i = t.find('Specifications')
    def rec(k): return None if k in WORDS or k.startswith('x-') or k.isdigit() or len(k) > 40 else o.setdefault(k, [set(), set(), 0, set()])
    for m in re.finditer(r'"([^"{}\[\]:,]{1,40})"\s*:\s*("|\[|\{|true|false|-?[\d.]+)', t):          # keys of the samples and of the JSON schema
        r = rec(m[1]); v = m[2]
        if r is None: continue
        g = re.match(r'(?:\s*"description"\s*:\s*"[^"]*"\s*,)?\s*"type"\s*:\s*"(\w+)"', t[m.end():]) if v == '{' else None
        if g: r[0].add(SAME.get(g[1].lower(), g[1].lower()))
        elif i < 0 or m.start() < i: r[3].add({'"': 'string', '[': 'array', '{': 'object', 't': 'boolean', 'f': 'boolean'}.get(v[0], 'number' if '.' in v else 'integer'))
    pos = i if i > 0 else 0; last = 0; body = t[pos:]
    for m in re.finditer(r'"([^"{}\[\]:,]{1,40})"\s*:?\s*'+TYPE+r'\b(?:\s*\(enum\))?', body, re.I):
        d = body[last:m.start()]; last = m.end(); r = rec(m[1])
        if r is None: continue
        e = [] if m[2].lower() != 'string' else [x for x in re.findall(r'(?::|•)\s*"([^"]{1,60})"', re.sub(r'^.*(Required|Optional|Conditional|Read Only|Create Only)\s', '', d))]
        r[0].add(SAME.get(m[2].lower(), m[2].lower())); r[1] |= set(e)
        if not e: r[2] = 1                                          # this row lists no values, so the key is free there
    for r in o.values(): r[0] |= r[3] if not r[0] else r[3] & {'array', 'object'}; del r[3]
    return o

def merge(pages):
    o = {}
    for p in pages:
        for k, (ty, en, free) in parse(p).items():
            r = o.setdefault(k, [set(), set(), 0]); r[0] |= ty; r[1] |= en; r[2] |= free
    return {k: [sorted(ty), sorted(en) if en and not free else []] for k, (ty, en, free) in sorted(o.items())}

GOOD = {('TYPE', 'USER'), ('ANAL', 'CBC'), ('ANAL', 'CBS'), ('ANAL', 'CBSC'), ('ANAL', 'CBR'), ('ACTIVE', 'STRENGTH'), ('ACTIVE', 'SERVICE'), ('ACTIVE', 'SPECIAL'), ('ACTIVE', 'VERTICAL'), ('TYPE', 'INTERNAL'), ('ZFROM', 'j'), ('ZTO', 'i')}          # right values that the manual page leaves out or misspells
_L = None
def live():
    """Keys with their place, as the program itself gave them (GET /info/db/...). Newer answers of this PC come first."""
    global _L
    if _L is None:
        _L = json.load(open(os.path.join(HERE, 'live_schemas.json'), encoding='utf8')); f = os.path.join(os.environ.get('MIDAS_WORK_DIR') or os.path.join(HERE, 'work'), 'live_newer.json')
        if os.path.isfile(f): _L['api'].update(json.load(open(f, encoding='utf8')))
    return _L
LETTER = {'string': 's', 'integer': 'i', 'number': 'n', 'boolean': 'b', 'array': 'a', 'object': 'o'}
def flat(s, at='', o=None):
    """JSON schema of /info -> {"ITEMS.FX": "n"}"""
    o = {} if o is None else o
    for k, v in (s.get('properties') or {}).items():
        p = (at+'.'+k).lstrip('.'); t = v.get('type'); c = ''.join(LETTER.get(x, '') for x in (t if isinstance(t, list) else [t])); o[p] = [c, v['enum']] if v.get('enum') else c; flat(v, p, o)
        if isinstance(v.get('items'), dict): flat(v['items'], p, o)
    return o
def keep_live(t, F, work):
    os.makedirs(work, exist_ok=True); f = os.path.join(work, 'live_newer.json'); o = json.load(open(f, encoding='utf8')) if os.path.isfile(f) else {}; o[t] = F; json.dump(o, open(f, 'w', encoding='utf8'), ensure_ascii=False); live()['api'][t] = F

_S = None
def load():
    global _S
    if _S is None:
        _S = json.load(open(FILE, encoding='utf8')); _S['api'].setdefault('DB/WSSF', {'pages': {}, 'keys': dict({k: [['number'], []] for k in ('SHEAR', 'BENDING', 'AXIAL', 'OUT_TORSION', 'OUT_SHEAR', 'OUT_BENDING')}, ID=[['integer'], []], GROUP_NAME=[['string'], []], ITEMS=[['array'], []])}); f = os.path.join(os.environ.get('MIDAS_WORK_DIR') or os.path.join(HERE, 'work'), 'schemas_newer.json')
        if os.path.isfile(f): _S['api'].update(json.load(open(f, encoding='utf8')))
    return _S
def keep(new, work):
    """Stores newer key lists beside the ones that came with the server; the shipped file stays as it is."""
    os.makedirs(work, exist_ok=True); f = os.path.join(work, 'schemas_newer.json'); o = json.load(open(f, encoding='utf8')) if os.path.isfile(f) else {}; o.update(new); json.dump(o, open(f, 'w', encoding='utf8'), ensure_ascii=False); load()['api'].update(new)

def kind(v): return 'boolean' if isinstance(v, bool) else 'integer' if isinstance(v, int) else 'number' if isinstance(v, float) else 'string' if isinstance(v, str) else 'array' if isinstance(v, list) else 'object' if isinstance(v, dict) else 'null'
squeeze = lambda s: re.sub(r'\s', '', s).lower()
def known(records):
    """All keys used inside existing records; MIDAS itself sent them, so they are right."""
    o = set()
    def go(v):
        if isinstance(v, dict): o.update(v); [go(x) for x in v.values()]
        elif isinstance(v, list): [go(x) for x in v[:3]]
    for r in list(records.values())[:50]: go(r)
    return o

def check(endpoint, body, also=()):
    """(errors, warnings) of a record against the official page. 'also' holds keys seen in the model."""
    s = load()['api'].get(endpoint.upper()); err, warn = [], []; P = live()['api'].get(endpoint.upper()) or {}; leaf = {}
    for x in P: leaf.setdefault(x.split('.')[-1], []).append(x)
    if not s and P: s = {'keys': {}}
    if not s: return [], ['No key list for %s; nothing could be checked.' % endpoint]
    K = s['keys']
    def go(v, at, path=''):
        if isinstance(v, list):
            for i, x in enumerate(v): go(x, '%s[%d]' % (at, i), path)
        elif isinstance(v, dict):
            for k, x in v.items():
                w = ('%s %s' % (at, k)).strip(); q = (path+'.'+k).lstrip('.')
                if P and k in K and k not in also and q not in P:
                    if k in leaf: warn.append('%s: the program has this key at another place: %s' % (w, ', '.join(leaf[k][:3])))
                    elif any(x.startswith(path+'.') for x in P) or not path: warn.append('%s: this key is on the manual page, but the program itself does not list it and may ignore it' % w)
                if k not in K:
                    if k in also or q in P: pass
                    else:
                        near = [q for q in K if q.lower() == k.lower()] or [q for q in K if squeeze(q)[:4] == squeeze(k)[:4]][:4]
                        err.append('%s: this key is not on the official page%s' % (w, '; did you mean '+', '.join(near) if near else '')); continue
                else:
                    ty, en = K[k]; t = kind(x); fits = {'integer': {'integer', 'number'}, 'number': {'number'}}.get(t, {t}); whole = t == 'number' and float(x).is_integer() and 'integer' in ty
                    if ty and not fits & set(ty) and not whole and not (t == 'object' and 'array' in ty) and not (t == 'array' and 'object' in ty):
                        err.append('%s: is %s, the official page wants %s' % (w, t, ' or '.join(ty))); continue
                    if en and isinstance(x, str) and x and x not in en and (k, x) not in GOOD and not (k == 'DAY' and re.fullmatch(r'[\d.]+', x)):
                        right = [q for q in en if squeeze(q) == squeeze(x)]
                        if right: err.append('%s: write "%s", not "%s"' % (w, right[0], x))
                        else: warn.append('%s: "%s" is not in the list of the official page: %s' % (w, x, ', '.join(en[:12])))
                go(x, w, q)
    for i, r in body.items():
        if not isinstance(r, dict): err.append('%s: the record must be an object' % i)
        else: go(r, i)
    return err, warn

def build(articles, catalog):
    import library
    T = {str(a['id']): a for a in articles}; o = {}; more = {}
    for i, a in T.items():                                                    # pages that name the path in their text but are not listed under it (PSC sections, vehicles of India, result pictures)
        g = re.search(r'\{base url\}\s*\+?\s*/?((?:db|ope|post|doc|view|design|rating)/[\w\-/]+)', library.plain(a['body'] or ''), re.I); e = g[1].upper() if g else 'DB/SECT' if a['title'].startswith('Section Properties') else None
        if e: more.setdefault(e, []).append(i)
    for e in catalog['api']:
        P = [T[i] for i in dict.fromkeys([str(p['id']) for p in e['pages']]+more.get(e['endpoint'].upper(), [])) if i in T]
        if P: o[e['endpoint'].upper()] = {'pages': {str(a['id']): a['updated_at'] for a in P}, 'keys': merge(library.plain(a['body'] or '') for a in P)}
    return {'made': time.strftime('%Y-%m-%d'), 'source': 'Official MIDAS CIVIL NX Online Manual: only key names, types and allowed values', 'api': o}

if __name__ == '__main__':
    sys.path.insert(0, HERE); s = build(json.load(open(sys.argv[1], encoding='utf8')), json.load(open(os.path.join(HERE, 'catalog.json'), encoding='utf8')))
    json.dump(s, open(FILE, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':')); print(len(s['api']), 'tables,', os.path.getsize(FILE), 'bytes')
