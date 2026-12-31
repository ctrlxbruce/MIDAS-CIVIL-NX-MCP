"""Plate forces and stresses in a form an engineer can use: per metre width, with local axes, principal and reinforcement moments, and the worst place for ULS and SLS."""
import math
import numpy as np
import checks, results
from midas_client import MidasError
F = ['Fxx', 'Fyy', 'Fxy', 'Mxx', 'Myy', 'Mxy', 'Vxx', 'Vyy']
def principal(x, y, s): c, r = (x+y)/2, math.hypot((x-y)/2, s); return c+r, c-r, math.degrees(.5*math.atan2(2*s, x-y)) if r else 0.0
def wood(mx, my, t):
    """Wood-Armer moments for bars along local x and y. (x, y) for the face in tension from positive moment, then (x, y) for the other face (as negative moments)."""
    a, b = mx+abs(t), my+abs(t)
    if a < 0 and b < 0: a = b = 0.0
    elif a < 0: a, b = 0.0, (my+t*t/abs(mx) if mx else my)
    elif b < 0: b, a = 0.0, (mx+t*t/abs(my) if my else mx)
    p, q = max(a, 0.0), max(b, 0.0); a, b = mx-abs(t), my-abs(t)
    if a > 0 and b > 0: a = b = 0.0
    elif a > 0: a, b = 0.0, (my-t*t/abs(mx) if mx else my)
    elif b > 0: b, a = 0.0, (mx-t*t/abs(my) if my else mx)
    return p, q, min(a, 0.0), min(b, 0.0)
def groups(m):
    """Combinations of the model by limit state, as MIDAS stores it (STRENGTH, SERVICE)"""
    o = {'ULS': [], 'SLS': []}; know = results.Cases(m)
    for t, k in (('LCOM-CONC', 'CBC'), ('LCOM-GEN', 'CB')):
        for r in m.table(t).values():
            g = {'STRENGTH': 'ULS', 'SERVICE': 'SLS', 'SERVICEABILITY': 'SLS'}.get(str(r.get('ACTIVE')).upper())
            if g: n = str(r.get('NAME')); o[g] += [results.join(n, k, x) for x in (('max', 'min') if know.two(n, k) else ('',))]
    return o
def named_load(r):
    """Stage results of one case differ only by their stage"""
    return str(r['Load'])+(', %s %s' % (r['Stage'], r.get('Step', '')) if str(r.get('Stage') or '').strip() else '')
def rows(m, M, cases, ids, position, average):
    more = {'NODE_FLAG': {'CENTER': position != 'nodes', 'NODES': position != 'centre'}}
    if average: more['AVERAGE_NODAL_RESULT'] = True
    H, D = results.table(m, 'PLATEFORCEUL', cases, ids, **more); o = []
    for r in results.named(H, D, ['Elem', 'Load', 'Node']+[k for k in ('Stage', 'Step') if k in H]+F):
        e = results.num(r['Elem']); v = [results.num(r[k]) for k in F]
        if e is None: continue
        if None in v: raise MidasError('Plate %s, load %s: a value is not a number' % (r['Elem'], r['Load']))
        n = results.num(r['Node']); q = dict(zip(F, v), element=int(e), load=named_load(r), at=int(n) if n is not None else 'centre'); q['Fmax'], q['Fmin'], _ = principal(q['Fxx'], q['Fyy'], q['Fxy']); q['Mmax'], q['Mmin'], q['angle'] = principal(q['Mxx'], q['Myy'], q['Mxy']); q['Vmax'] = math.hypot(q['Vxx'], q['Vyy']); q['Mx+'], q['My+'], q['Mx-'], q['My-'] = wood(q['Mxx'], q['Myy'], q['Mxy']); o.append(q)
    return o
def stresses(m, cases, ids, position):
    """MPa, top and bottom. Top is the +z side of the local axes."""
    H, D = results.table(m, 'PLATESTRESSL', cases, ids, ('N', 'mm'), NODE_FLAG={'CENTER': position != 'nodes', 'NODES': position != 'centre'}); P = [i for i, h in enumerate(H) if h == 'Part']
    if len(P) != 2: raise MidasError('The plate stress table has not one part for top and one for bottom. Columns: '+', '.join(H))
    I = {k: H.index(k) for k in ('Elem', 'Load', 'Node')}; o = []
    for r in D:
        e = results.num(r[I['Elem']])
        if e is None: continue
        q = {'element': int(e), 'load': named_load({k: r[H.index(k)] for k in ('Load', 'Stage', 'Step') if k in H}), 'at': int(results.num(r[I['Node']])) if results.num(r[I['Node']]) is not None else 'centre'}
        for i, end in ((P[0], P[1]), (P[1], len(H))):
            s = 'top' if str(r[i]).strip().lower().startswith('t') else 'bottom'
            for k in ('Sig-xx', 'Sig-yy', 'Sig-xy', 'Sig-Max', 'Sig-Min', 'Sig-EFF'):
                j = H.index(k, i, end); v = results.num(r[j])
                if v is None: raise MidasError('Plate stress of %s is not a number' % r[I['Elem']])
                q['%s %s' % (k, s)] = v
        o.append(q)
    return o
def sign(M, R, S):
    """Which face does a positive moment pull? Taken from the results themselves: 6M/t2 against (top - bottom)/2."""
    K = {(s['element'], s['load'], s['at']): s for s in S}; a = []
    for r in R:
        s = K.get((r['element'], r['load'], r['at'])); t = float((M['THIK'].get(str(M.E[r['element']].get('SECT'))) or {}).get('T_IN') or 0)
        if s and t and abs(r['Mxx']) > 1e-6: a.append(((s['Sig-xx top']-s['Sig-xx bottom'])/2, 6*r['Mxx']/t**2/1000))
    a = [x for x in a if abs(x[1]) > 1e-6]
    if not a: return 'not checked (no bending stress to compare)'
    k = sum(x*y for x, y in a)/sum(y*y for _, y in a)
    return 'positive moment pulls the %s face; stress = %.3f x 6M/t2 at %d places%s' % ('top (+z)' if k > 0 else 'bottom (-z)', abs(k), len(a), '' if .97 < abs(k) < 1.03 else '. THIS SHOULD BE 1.000: thickness, averaging or units do not fit')
def axis(v):
    i = int(np.argmax(abs(v))); return '%sglobal %s%s' % ('-' if v[i] < 0 else '', 'XYZ'[i], '' if abs(v[i]) > .999 else ' turned %.0f deg' % math.degrees(math.acos(min(1, abs(v[i])))))
SHOW = F+['Mmax', 'Mmin', 'Vmax', 'Fmax', 'Fmin', 'Mx+', 'My+', 'Mx-', 'My-']
def worst(M, R, keys, per=1):
    o = []
    for k in keys:
        v = [r for r in R if k in r]
        for up in ((True,) if k in ('Vmax', 'Mx+', 'My+') else (False,) if k in ('Mx-', 'My-') else (True, False)):
            if not v: continue
            r = (max if up else min)(v, key=lambda q: q[k])
            if abs(r[k]) < 1e-9: continue
            e = M.E.get(r['element']); p = M.X.get(r['at']) if r['at'] != 'centre' else sum(M.points(e))/len(M.nodes(e)) if e else None
            o.append({'result': k, 'side': 'max' if up else 'min', 'value': round(r[k], 5), 'load': r['load'], 'element': r['element'], 'at': r['at'], 'XYZ': [round(float(x), 3) for x in p] if p is not None else None, 'thickness_no': e and e.get('SECT'), 'with': {x: round(r[x], 4) for x in (F if k in SHOW else []) if x != k}})
    return o
def run(m, sets, ids=None, position='both', average=False, stress=True, M=None):
    """sets: {'ULS': [...], 'SLS': [...]}"""
    M = M or checks.Model(m); P = {i for i, e in M.E.items() if e.get('TYPE') == 'PLATE'}
    if not P: raise MidasError('The open model has no plate elements.')
    if ids and set(ids)-P: raise MidasError('Not plate elements: '+checks.some(sorted(set(ids)-P)))
    o = {'units': 'forces kN/m, moments kNm/m, shears kN/m (per metre width); stresses MPa', 'sets': {}, 'notes': []}; allr = []
    know = results.Cases(m)
    for g, C in sets.items():
        C = know.correct(C, o['notes'])
        R = rows(m, M, C, ids, position, average); S = stresses(m, C, ids, position) if stress else []; want = set(ids or P); have = {r['element'] for r in R}
        if want-have: o['notes'].append('%s: no values for plates %s' % (g, checks.some(sorted(want-have))))
        o['sets'][g] = {'load_cases': C, 'rows': len(R), 'worst': worst(M, R, SHOW), 'worst_stress_MPa': worst(M, S, [k for k in (S[0] if S else {}) if k.startswith('Sig')])}
        if S: o['sets'][g]['sign_of_moments'] = sign(M, R, S)
        allr += [dict(r, set=g) for r in R]
        if any(':' in c for c in C): o['notes'].append('%s has envelopes or moving loads: values of different columns in one row need not act together, so Mmax, Mmin, Vmax and the reinforcement moments of these rows are not exact. Use midas_envelopes for forces that act together.' % g)
    ax = {}
    for i in sorted(ids or P):
        a = checks.plate_axes(M.points(M.E[i])); ax.setdefault((axis(a[0]), axis(a[1]), axis(a[2])), []).append(i)
    import safety
    o['local_axes'] = [{'x': k[0], 'y': k[1], 'z (top face)': k[2], 'plates': safety.ranges(v)[:200], 'number': len(v)} for k, v in sorted(ax.items(), key=lambda q: -len(q[1]))[:12]]
    if len(ax) > 1: o['notes'].append('The plates have %d different local axes: Mxx does not mean the same direction everywhere. See local_axes.' % len(ax))
    o['meaning'] = {'Mxx': 'moment per metre that stresses the bars along local x', 'Mx+ My+ Mx- My-': 'Wood-Armer moments for bars along local x and y (Mxy is included)', 'at': 'node number, or centre of the plate'}
    if position != 'centre': o['notes'].append('Values at nodes next to point supports, corners and point loads rise with every finer mesh. Judge them at the face of the support or over a design strip.')
    return o, allr
