"""Envelopes worked out outside MIDAS from the single load cases: nested combinations, signed extremes, which case governs, and the forces that act at the same time."""
import math, re
from collections import defaultdict
import results
from midas_client import MidasError
TAB = ('LCOM-CONC', 'LCOM-GEN', 'LCOM-STEEL', 'LCOM-SRC', 'LCOM-STLCOMP')
KIND = {'beam': ('BEAMFORCE', 'BEAMFORCEVBM', 'Elem', 'Part', ['Axial', 'Shear-y', 'Shear-z', 'Torsion', 'Moment-y', 'Moment-z']),
        'plate': ('PLATEFORCEUL', 'PLATEFORCEULVBM', 'Elem', 'Node', ['Fxx', 'Fyy', 'Fxy', 'Mxx', 'Myy', 'Mxy', 'Vxx', 'Vyy']),
        'reaction': ('REACTIONG', None, 'Node', None, ['FX', 'FY', 'FZ', 'MX', 'MY', 'MZ']), 'displacement': ('DISPLACEMENTG', None, 'Node', None, ['DX', 'DY', 'DZ', 'RX', 'RY', 'RZ'])}

def tree(m, table):
    """{name: (type 0 add, 1 envelope, 2 abs, 3 srss; [(code, name, factor)])}"""
    o = {}
    for r in m.table(table).values(): o[str(r.get('NAME'))] = (int(r.get('iTYPE') or 0), [(str(c.get('ANAL')).upper(), str(c.get('LCNAME')), float(c.get('FACTOR') or 0)) for c in r.get('vCOMB') or []])
    return o
def cycles(T):
    """Combinations that use themselves, directly or through others"""
    o = []; seen = {}
    def go(n, path):
        if n in path: o.append(' > '.join(path[path.index(n):]+[n])); return
        if seen.get(n): return
        for c, k, _ in T.get(n, (0, []))[1]:
            if c.startswith('CB'): go(k, path+[n])
        seen[n] = 1
    for n in T: go(n, [])
    return list(dict.fromkeys(o))
def lost(T): return ['%s uses %s, which is not there' % (n, k) for n, (_, L) in T.items() for c, k, _ in L if c.startswith('CB') and k not in T]
def leaves(T, n, seen=()):
    if n in seen: raise MidasError('Combination %s uses itself: %s' % (n, ' > '.join(seen+(n,))))
    if n not in T: raise MidasError('Combination "%s" is not in the model. Names: %s' % (n, ', '.join(list(T)[:20])))
    o = set()
    for c, k, _ in T[n][1]: o |= leaves(T, k, seen+(n,)) if c.startswith('CB') else {(c, k)}
    return o

class Values:
    """Results of the single cases. pick(case, place, component, sign) -> (value, forces at the same time or None, side)"""
    def __init__(self, m, kind, need, ids=None):
        self.know = results.Cases(m); self.kind = kind; n, v, self.id, self.pos, self.C = KIND[kind]; self.V = {}; self.where = {}; more = {'NODE_FLAG': {'CENTER': True, 'NODES': True}} if kind == 'plate' else {}
        for c, k in sorted(need):
            if c in ('ST', 'CS', 'TH') and c != 'TH': self.V[c, k] = {'': self.read(m, n, '%s(%s)' % (k, c), ids, more)}
            elif c == 'RS': self.V[c, k] = {'RS': self.read(m, n, '%s(RS)' % k, ids, more)}
            elif c in ('MV', 'SM', 'TH'):
                q = {}
                for s in ('max', 'min'):
                    name = '%s(%s:%s)' % (k, c, s); q[s] = self.read(m, n, name, ids, more)
                    if v:
                        try: q['at '+s] = self.together(m, v, name, ids, more)
                        except MidasError as e:
                            if 'UNKNOWN' in str(e): raise
                self.V[c, k] = q
            else: raise MidasError('Load type %s of %s is not known here' % (c, k))
    def key(self, r):
        i = results.num(r[self.id])
        if i is None: return None
        p = str(r[self.pos]).strip() if self.pos else ''
        return (int(i), p.split('[')[0] if self.kind == 'beam' else re.sub(r'^cent.*', 'centre', p, flags=re.I))
    def read(self, m, n, name, ids, more):
        H, D = results.table(m, n, [name], ids, know=self.know, last=True, **more); o = {}; C = [c for c in self.C if any(h.split('(')[0] == c for h in H)]
        for r in results.named(H, D, [self.id]+([self.pos] if self.pos else [])+C):
            k = self.key(r); v = {c: results.num(r[c]) for c in C}
            if k is None: continue
            if None in v.values(): raise MidasError('%s of %s: a value is not a number' % (name, k))
            if k in o and o[k] != v: raise MidasError('%s: more than one row for %s %s. Give one load case per name, without stages.' % (name, *k))
            o[k] = v
        return o
    def together(self, m, n, name, ids, more):
        H, D = results.table(m, n, [name], ids, know=self.know, ITEM_TO_DISPLAY=self.C, **more); o = {}
        for r in results.named(H, D, [self.id, self.pos, 'Component']+self.C):
            k = self.key(r)
            if k: o[k, str(r['Component'])] = {c: results.num(r[c]) for c in self.C}
        return o
    def places(self):
        S = [set(x) for q in self.V.values() for s, x in q.items() if not s.startswith('at ')]
        if not S: return []
        full = set.union(*S); miss = {n: len(full-set(x)) for n, q in self.V.items() for s, x in q.items() if not s.startswith('at ') and full-set(x)}
        if miss: raise MidasError('Results are not complete: '+', '.join('%s(%s) has no value at %d places' % (k, c, v) for (c, k), v in miss.items()))
        return sorted(full)
    def pick(self, leaf, at, c, up):
        q = self.V[leaf]
        if '' in q: v = q[''][at]; return v[c], v, ''
        if 'RS' in q: v = abs(q['RS'][at][c]); return (v if up else -v), None, '+' if up else '-'
        s = 'max' if up else 'min'; t = q.get('at '+s, {}).get((at, c)); v = q[s][at][c]
        if t and (None in t.values() or abs(t[c]-v) > 1e-3*max(1, abs(v))): t = None                        # not the same number: do not claim that the others belong to it
        return v, t, s

def solve(T, n, V, at, c, up, f=1.0):
    """Extreme of combination n: (value, forces at the same time or None, [(factor, case, side)])"""
    typ, L = T[n]; R = []
    for code, k, g in L:
        h = f*g; u = up if h >= 0 else not up
        if code.startswith('CB'): v, w, path = solve(T, k, V, at, c, u); R.append((h*v, w and {a: h*b for a, b in w.items()}, [(h*x, y, s) for x, y, s in path], k)); continue
        v, w, s = V.pick((code, k), at, c, u); R.append((h*v, w and {a: h*b for a, b in w.items()}, [(h, '%s(%s)' % (k, code), s)], None))
    if not R: raise MidasError('Combination %s has no terms' % n)
    if typ == 1: b = (max if up else min)(R, key=lambda r: r[0]); return b[0], b[1], b[2]
    if typ in (2, 3):                                                         # a size only; it acts with both signs
        S = []
        for (code, k, g) in L: S.append(max(abs((solve(T, k, V, at, c, u) if code.startswith('CB') else V.pick((code, k), at, c, u))[0]) for u in (True, False))*abs(f*g))
        v = sum(S) if typ == 2 else math.sqrt(sum(x*x for x in S)); return (v if up else -v), None, [q for r in R for q in r[2]]
    w = {a: sum(r[1][a] for r in R) for a in R[0][1]} if all(r[1] for r in R) else None
    return sum(r[0] for r in R), w, [q for r in R for q in r[2]]

def run(m, table, names, kind, comps, ids=None, against=False):
    T = tree(m, table)
    if not T: raise MidasError('The table %s has no combinations.' % table)
    cy = [c for c in cycles(T)]
    if cy: raise MidasError('Combinations go in a circle: '+'; '.join(cy))
    if lost(T): raise MidasError('; '.join(lost(T)[:5]))
    names = names or [n for n in T if T[n][0] == 1] or list(T); need = set().union(*(leaves(T, n) for n in names)); C = KIND[kind][4]; comps = comps or C
    bad = [c for c in comps if c not in C]
    if bad: raise MidasError('Not a component of %s: %s. Components: %s' % (kind, ', '.join(bad), ', '.join(C)))
    if len(need) > 120: raise MidasError('%d single load cases are needed. Give fewer combinations.' % len(need))
    V = Values(m, kind, need, ids); P = V.places(); rows, worst = [], {}
    for n in names:
        for c in comps:
            for up in (True, False):
                for at in P:
                    v, w, path = solve(T, n, V, at, c, up); r = {'combination': n, 'component': c, 'side': 'max' if up else 'min', 'number': at[0], 'position': at[1], 'value': v, 'governing': path, 'at_the_same_time': w}; rows.append(r); k = (c, up)
                    if k not in worst or (v > worst[k]['value'] if up else v < worst[k]['value']): worst[k] = r
    chk = None
    if against:                                                               # the envelopes of MIDAS itself must be the same
        chk = []; big = {}
        for n in names:
            t = 'CBC' if table == 'LCOM-CONC' else 'CBS' if table == 'LCOM-STEEL' else 'CB'; more = {'NODE_FLAG': {'CENTER': True, 'NODES': True}} if kind == 'plate' else {}
            for s in ('max', 'min') if V.know.two(n, t) is not False else ('',):
                try: big[n, s] = V.read(m, KIND[kind][0], '%s(%s%s)' % (n, t, ':'+s if s else ''), ids, more)
                except MidasError as e: chk.append('%s: %s' % (n, str(e)[:150]))
        d = [(abs(r['value']-q[r['number'], r['position']][r['component']]), r, q[r['number'], r['position']][r['component']]) for r in rows for q in [big.get((r['combination'], r['side'])) or big.get((r['combination'], ''))] if q and (r['number'], r['position']) in q]
        b = sorted([x for x in d if x[0] > 1e-3*max(1, abs(x[2]))], key=lambda x: -x[0]); chk = {'compared': len(d), 'different': len(b), 'worst': [{'combination': r['combination'], 'component': r['component'], 'side': r['side'], 'at': [r['number'], r['position']], 'here': round(r['value'], 4), 'midas': q} for _, r, q in b[:5]], 'not_read': chk}
    return {'combinations': names, 'single_cases': ['%s(%s)' % (k, c) for c, k in sorted(need)], 'places': len(P), 'worst': [dict(r, governing=say(r['governing'])) for r in worst.values()], 'compared_with_midas': chk}, rows
def say(p):
    s = defaultdict(float)
    for f, n, x in p: s[n+(':'+x if x else '')] += f
    return ' + '.join('%.4g x %s' % (f, n) for n, f in s.items()).replace('+ -', '- ')
def coverage(m, table):
    """Which load cases are in which combination, and which are in none"""
    import loadcomb
    T = tree(m, table); cy = cycles(T); al = [c for c, _, _ in loadcomb.cases(m)]; M = {}
    for n in T:
        if any(n in c.split(' > ') for c in cy): continue
        try: M[n] = {'%s(%s)' % (k, c) for c, k in leaves(T, n)}
        except MidasError: M[n] = set()
    used = set().union(*M.values()) if M else set(); live = [c for c in al if c.endswith('(MV)')]; st = {r.get('NAME'): r.get('TYPE') for r in m.table('STLD').values()}; liv = [n+'(ST)' for n, t in st.items() if t in ('L', 'IL', 'LS')]
    return {'cases_in_model': len(al), 'combinations': len(T), 'cases_in_no_combination': [c for c in al if c not in used and st.get(c[:-4]) not in loadcomb.STAGETYPE], 'only_for_the_stages': [c for c in al if st.get(c[:-4]) in loadcomb.STAGETYPE], 'names_that_do_not_exist': sorted(c for c in used if c not in al and not re.search(r'\((CS|TH)\)$', c)), 'circles': cy, 'missing_combinations': lost(T), 'used_in': {c: sum(c in x for x in M.values()) for c in al},
            'traffic': 'moving load cases in the model: '+', '.join(live) if live else 'NO TRAFFIC. The model has no moving load case%s. These combinations must not be called "with live load" or "complete for IRC:6".' % (' (static live load only: %s)' % ', '.join(liv) if liv else '')}
