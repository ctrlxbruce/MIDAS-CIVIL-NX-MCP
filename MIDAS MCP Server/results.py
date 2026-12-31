"""One place that asks MIDAS for result tables and refuses everything that is not clean: wrong units, broken rows, no values."""
import math, re
import facts
from midas_client import Midas, MidasError, MidasUnknownState, shape
KEYS = {'Index', 'Node', 'Elem', 'Load', 'Part', 'Stage', 'Step', 'SectionPosition', 'Component'}
def num(x):
    try: v = float(x); return v if math.isfinite(v) else None
    except (TypeError, ValueError): return None
def base(c):
    """"ULS-1(CB:max)" -> ("ULS-1", "CB", "max")"""
    g = re.fullmatch(r'(.*?)\s*\(\s*(ST|CS|RS|TH|MV|SM|PO|NL|EN|CB\w*)?\s*:?\s*(max|min|all)?\s*\)', str(c).strip(), re.I); return (g[1], (g[2] or '').upper(), (g[3] or '').lower()) if g else (str(c).strip(), '', '')
class MissingCase(MidasError):
    """MIDAS gave no rows for a case that was asked for. A report must stop here, not go on without the case."""
COMB = {'CB': 'LCOM-GEN', 'CBC': 'LCOM-CONC', 'CBS': 'LCOM-STEEL', 'CBR': 'LCOM-SRC', 'CBSC': 'LCOM-STLCOMP'}
TWO = ('MV', 'SM', 'TH'); ONE = ('ST', 'CS')                                  # with highest and lowest value; with one value
SPOT = {'ST': ('STLD', lambda r: r.get('NAME')), 'MV': ('MVLDid', lambda r: r.get('LCNAME')), 'RS': ('SPLC', lambda r: r.get('NAME')), 'SM': ('SMLC', lambda r: r.get('NAME')), 'TH': ('THIS', lambda r: (r.get('COMMON') or {}).get('NAME'))}
plain = lambda n: ''.join(str(n).split()).lower()                             # MIDAS does not look at blanks and capitals in names
def split(c):
    """"ULS-1(CB:max)" -> name, type, side; the type is empty if none was given. A name may end with brackets itself."""
    g = re.fullmatch(r'(.+?)\s*\(\s*([A-Za-z]{2,5})\s*(?::\s*(max|min|all))?\s*\)', str(c).strip(), re.I)
    return (g[1], g[2].upper(), (g[3] or '').lower()) if g and g[2].upper() in KNOWN else (str(c).strip(), '', '')
KNOWN = {'ST', 'CS', 'RS', 'TH', 'MV', 'SM', 'PO', 'NL', 'EN', 'BF', 'ES', 'NES', 'GI', 'CB', 'CBS', 'CBC', 'CBR', 'CBF', 'CBA', 'CBSC', 'CBCFS', 'CBSM', 'CBLN'}
join = lambda n, t, s='': '%s(%s%s)' % (n, t, ':'+s if s else '')
class Cases:
    """What the open model knows about its cases. Reads each table once; make a new one for every request or job."""
    def __init__(self, m): self.m = m; self.T = {}
    def rows(self, t):
        if t not in self.T:
            try: self.T[t] = list(self.m.table(t).values())
            except MidasUnknownState: raise
            except MidasError: self.T[t] = []
        return self.T[t]
    def staged(self): return bool(self.rows('STAG'))
    def comb(self, n, code):
        """(type code, record) of a combination; first in the table of its own type"""
        for k in [code]*(code in COMB)+[k for k in COMB if k != code]:
            for r in self.rows(COMB[k]):
                if plain(r.get('NAME')) == plain(n): return k, r
        return None, None
    def two(self, n, code, seen=()):
        """True: has a highest and a lowest value. False: one value. None: not known, both ways are tried. Looks into combinations inside combinations."""
        code = code.upper()
        if code in TWO or code == 'EN': return True
        if code in ONE: return False
        if not code.startswith('CB'): return None
        k, r = self.comb(n, code)
        if r is None or (k, plain(n)) in seen: return None
        t = int(r.get('iTYPE') or 0)
        if t == 1: return True
        q = [self.two(str(c.get('LCNAME')), str(c.get('ANAL') or ''), seen+((k, plain(n)),)) for c in r.get('vCOMB') or []]
        return True if True in q else None if None in q or t or not q else False
    def correct(self, cases, notes):
        """The names as MIDAS wants them: type, table of the combination, and :max / :min where the case has them"""
        o = []; say = lambda a, b, w: notes.append('%s was asked as %s: %s.' % (a, b, w))
        for c in cases:
            n, t, s = split(c)
            if not t:
                h = [k for k, (T, f) in SPOT.items() if any(plain(f(r)) == plain(n) for r in self.rows(T))]+[k for k in COMB if any(plain(r.get('NAME')) == plain(n) for r in self.rows(COMB[k]))]
                if len(h) != 1: raise MidasError('Load case "%s" needs its type, such as "Self Weight(ST)", "Dead Load(CS)", "LL(MV:max)" or "ULS-1(CB)".%s Nothing was asked.' % (c, ' The name is there as %s.' % ', '.join(join(n, k) for k in h) if h else ''))
                t = h[0]; say(c, join(n, t), 'the type was missing')
            if t in COMB:
                k, r = self.comb(n, t)
                if k and k != t: say(join(n, t), join(n, k), 'the combination is in the table %s' % COMB[k]); t = k
            w = self.two(n, t)
            if w is False and s: say(join(n, t, s), join(n, t), 'it has one value, no highest and lowest'); s = ''
            if w and s in ('', 'all'):
                if not s: say(join(n, t), 'max and min', 'it has a highest and a lowest value')
                o += [join(n, t, 'max'), join(n, t, 'min')]
            else: o.append(join(n, t, s))
        return list(dict.fromkeys(o))
    def why(self, c):
        n, t, s = split(c)
        if t == 'CS': return 'the model has no construction stages' if not self.staged() else 'no such stage result; names are for example "Dead Load(CS)", "Tendon Primary(CS)", "Summation(CS)"'
        T, f = SPOT.get(t) or (COMB.get(t), lambda r: r.get('NAME'))
        if not T: return 'not known in the model'
        N = [str(f(r)) for r in self.rows(T)]
        if any(plain(x) == plain(n) for x in N): return 'it is in the model, but has no such result: not analysed, or no values of this kind'
        import difflib
        near = difflib.get_close_matches(n, N, 3, .5); return 'not in the table %s of the model%s' % (T, '; near names: '+', '.join(near) if near else '')
def loadcol(H): return next((i for i, h in enumerate(H) if h in ('Load', 'LoadCase', 'LoadCombination')), None)
def lost(H, D, cases):
    """Cases that were asked for and are not in the answer, by name and by side (max, min)"""
    i = loadcol(H)
    if not cases or i is None: return []
    G = {}
    for r in D:
        n, _, s = base(r[i]); G.setdefault(plain(n), set()).add(s); G.setdefault(plain(r[i]), set()).add('')
    A = [split(c) for c in cases]; o = []
    for c, (n, t, s) in zip(cases, A):
        k = plain(n); g = G.get(k)
        if g is None:                                                         # the API was seen to cut names to 20 letters
            q = [x for x in G if len(x) >= 16 and k.startswith(x)]; g = G[q[0]] if len(q) == 1 and sum(plain(a[0]).startswith(q[0]) for a in A) == sum(plain(a[0]) == k for a in A) else None
        many = len({a[2] for a in A if plain(a[0]) == k and a[2]}) > 1         # max and min asked: rows without a side cannot be told apart
        if g is None or s and s not in g and ('' not in g or many or g & {'max', 'min'}): o.append(c)
    return o
def dress(t):
    """Heading without blanks, and rows as lists"""
    H = [''.join(str(h).split()) for h in t['HEAD']]; D = [list(r) for r in t.get('DATA') or []]
    if any(len(r) != len(H) for r in D): raise MidasError('rows do not fit the heading. Not used.')
    return H, D
def merge(parts):
    """Several tables as one. A column is known by its name and how often it came; missing values are empty."""
    if len(parts) == 1: return parts[0]
    K = []; tag = []
    for t in parts:
        n = {}; q = []
        for h in t['HEAD']: n[h] = n.get(h, 0)+1; q.append((h, n[h]))
        tag.append(q); at = 0
        for k in q:
            if k in K: at = K.index(k)+1
            else: K.insert(at, k); at += 1
    D = []
    for q, t in zip(tag, parts):
        j = [q.index(k) if k in q else None for k in K]; D += [['' if i is None else r[i] for i in j] for r in t['DATA']]
    if 'Index' in [k[0] for k in K]:
        i = [k[0] for k in K].index('Index')
        for n, r in enumerate(D, 1): r[i] = str(n)
    return dict(parts[0], HEAD=[k[0] for k in K], DATA=D, SUB_TABLES=[d for t in parts for d in t.get('SUB_TABLES') or []])
def stageable(kind):
    """Can this table be asked for construction stages? Known from the official list."""
    import json, os
    global _RT
    if _RT is None: _RT = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'result_tables.json'), encoding='utf8'))
    return kind not in _RT or 'constructionStage' in _RT[kind][2]
_RT = None
def ask(m, a, cases=None, notes=None, know=None, steps=None, stages=False, timeout=900):
    """The one way to a result table. Returns (table with clean heading or None if MIDAS has no rows, cases as they were asked).
    Corrects the names, asks for stage results and other results in two requests, and raises MissingCase if one asked case, side or stage step is not in the answer."""
    notes = [] if notes is None else notes; know = know or Cases(m); kind = a['TABLE_TYPE']; can = stageable(kind)
    if kind in facts.COMPONENTS: a.setdefault('COMPONENTS', facts.COMPONENTS[kind])
    def one(C, cs):
        q = dict(a)
        if C: q['LOAD_CASE_NAMES'] = C
        if cs: q['OPT_CS'] = True; q.update({'STAGE_STEP': steps} if steps else {})
        elif can and know.staged(): q['OPT_CS'] = False                       # without it MIDAS stays in the stage it shows, which may be a construction stage
        t = shape(m.call('POST', '/post/TABLE', {'Argument': q}, timeout))
        if not isinstance(t, dict) or not t.get('HEAD') or not t.get('DATA'): return None
        try: H, D = dress(t)
        except MidasError as e: raise MidasError('%s: %s' % (kind, e))
        return dict(t, HEAD=H, DATA=D)
    if not cases:
        t = one(None, bool(steps or stages))
        if t is None: return None, []
        if steps: step(t, steps, kind)
        return t, []
    C = know.correct(cases, notes); cs = [c for c in C if split(c)[1] == 'CS']; other = [c for c in C if c not in cs]
    if steps and not cs: raise MidasError('Stage steps go with stage results only, such as "Dead Load(CS)" or "Summation(CS)". Nothing was asked.')
    if cs and not can: raise MidasError('The table %s has no construction stage results. Nothing was asked.' % kind)
    G = [(cs, True)] if cs else []; twin = {}
    for c in other: twin.setdefault(plain(split(c)[0]), {}).setdefault(split(c)[1], []).append(c)
    n = max([len(v) for v in twin.values()], default=0)                        # the same name as case and as combination: the answer does not say which, so they are asked one after the other
    for i in range(n): G.append(([c for v in twin.values() if i < len(v) for c in list(v.values())[i]], False))
    P = []; left = []
    for L, f in G:
        t = one(L, f); bad = lost(t['HEAD'], t['DATA'], L) if t else list(L)
        if t: P.append((t, L))
        for c in list(bad) if not f else []:                                  # not sure whether it has two sides: the other way is tried once
            x, k, s = split(c)
            if know.two(x, k) is not None: continue
            alt = [join(x, k)] if s else [join(x, k, 'max'), join(x, k, 'min')]
            if s and any(p[1] == alt for p in P): bad.remove(c); continue
            r = one(alt, f)
            if r and not lost(r['HEAD'], r['DATA'], alt): P.append((r, alt)); bad.remove(c); notes.append('%s has %s in MIDAS.' % (join(x, k), 'one value only' if s else 'a highest and a lowest value'))
        left += bad
    if left and len(left) == len(C) and not P: return None, C
    if left: raise MissingCase('%s: no result for %s. MIDAS left %s out without saying so. Nothing was used.' % (kind, '; '.join('%s (%s)' % (c, know.why(c)) for c in left[:8])+(' and %d more' % (len(left)-8) if len(left) > 8 else ''), 'it' if len(left) == 1 else 'them'))
    if n > 1:
        clash = {k for k, v in twin.items() if len(v) > 1}
        for t, L in P:
            i = loadcol(t['HEAD']); q = {(plain(split(c)[0]), split(c)[2]): c for c in L}
            for r in t['DATA'] if i is not None else []:
                b = base(r[i])
                if plain(b[0]) in clash: r[i] = q.get((plain(b[0]), b[2]), r[i])
    if steps: step(P[0][0], steps, kind)
    if len({(str(t.get('FORCE')), str(t.get('DIST'))) for t, _ in P}) > 1: raise MidasError(kind+': MIDAS answered in different units. Not used.')
    return merge([t for t, _ in P]), [c for _, L in P for c in L]
def step(t, steps, kind):
    H = t['HEAD']
    if not {'Stage', 'Step'} <= set(H): return
    have = {plain('%s:%s' % (r[H.index('Stage')], r[H.index('Step')])) for r in t['DATA']}; bad = [s for s in steps if plain(s) not in have]
    if bad: raise MissingCase('%s: no result for the stage step %s. MIDAS has: %s. Nothing was used.' % (kind, ', '.join(bad), ', '.join(sorted({'%s:%s' % (r[H.index('Stage')], r[H.index('Step')]) for r in t['DATA']})[:12])))
def norows(m, H, D, know=None, side=None):
    """All cases were asked for: cases of the model that are not in the answer. For a note only, a case may rightly have no values."""
    i = loadcol(H); know = know or Cases(m)
    if i is None: return []
    G = {plain(base(r[i])[0]) for r in D}; return [join(f(r), k) for k, (T, f) in SPOT.items() for r in know.rows(T) if f(r) and plain(f(r)) not in G]+[join(r.get('NAME'), k) for k, T in COMB.items() for r in know.rows(T) if plain(r.get('NAME')) not in G]
def final(H, D, know):
    """Only the last step of the last construction stage: the state in which the other results are added"""
    if 'Stage' not in H: return D
    i = H.index('Stage'); j = H.index('Step') if 'Step' in H else None; S = {str(r[i]) for r in D if str(r[i]).strip()}; N = [str(r.get('NAME')) for r in know.rows('STAG') if any(plain(r.get('NAME')) == plain(x) for x in S)]
    if not S: return D
    if not N: raise MidasError('The last construction stage could not be found in the results: '+', '.join(sorted(S)[:8]))
    q = [r for r in D if plain(r[i]) == plain(N[-1])]
    if j is not None: z = max({str(r[j]) for r in q}, key=lambda x: ('last' in x.lower(), x)); q = [r for r in q if str(r[j]) == z]
    return q+[r for r in D if not str(r[i]).strip()]
def table(m, kind, cases=None, ids=None, unit=('kN', 'm'), know=None, last=False, **more):
    """(heading without blanks, rows) in the asked unit. last: of stage results only the final state"""
    a = {'TABLE_NAME': 'SS_Table', 'TABLE_TYPE': kind, 'UNIT': {'FORCE': unit[0], 'DIST': unit[1]}, 'STYLES': {'FORMAT': 'Fixed', 'PLACE': 9}, **more}; know = know or Cases(m)
    if ids: a['NODE_ELEMS'] = {'KEYS': [int(i) for i in ids]}
    t, C = ask(m, a, cases, know=know)
    if t is None: raise MissingCase('No %s results%s. Has the analysis been run, and are the names exact, including (ST), (CS), (MV:max) or (CB:max)?%s' % (kind, ' for '+', '.join(cases) if cases else '', ' '+'; '.join('%s: %s' % (c, know.why(c)) for c in C[:5]) if C else ''))
    if (str(t.get('FORCE', '')).upper(), str(t.get('DIST', '')).upper()) != (unit[0].upper(), unit[1].upper()): raise MidasError('%s: MIDAS answered in %s, %s and not in %s, %s. Not used.' % (kind, t.get('FORCE'), t.get('DIST'), *unit))
    return t['HEAD'], final(t['HEAD'], t['DATA'], know) if last else t['DATA']
def named(H, D, want):
    """Rows as dictionaries; want = {column: name in the answer}. Columns are found by their start: "FX(kN)" fits FX."""
    I = {}
    for k in want:
        n = [i for i, h in enumerate(H) if h == k] or [i for i, h in enumerate(H) if h.split('(')[0] == k]
        if not n: raise MidasError('The result table has no column %s. Columns: %s' % (k, ', '.join(H)))
        I[k] = n[0]
    return [{k: r[i] for k, i in I.items()} for r in D]
def reactions(m, cases):
    """{case: {node: [FX, FY, FZ, MX, MY, MZ]}} in kN, m. Rows without a node (sums) are left out."""
    H, D = table(m, 'REACTIONG', cases, last=True); o = {}; N = {}
    for c in cases or []: N.setdefault(plain(base(c)[0]), set()).add(split(c)[1])
    if any(len(v) > 1 for v in N.values()): raise MidasError('Two cases of different type have the same name. Ask for their reactions one after the other.')
    mom = all(any(h.split('(')[0] == k for h in H) for k in ('MX', 'MY', 'MZ')); C = ['FX', 'FY', 'FZ']+(['MX', 'MY', 'MZ'] if mom else [])
    for r in named(H, D, ['Node', 'Load']+C):
        n = num(r['Node']); v = [num(r[c]) for c in C]
        if n is None: continue
        if None in v: raise MidasError('Reaction of node %s, load %s is not a number.' % (r['Node'], r['Load']))
        o.setdefault(base(r['Load'])[0], {})[int(n)] = v+[0]*(6-len(v))
    return o
