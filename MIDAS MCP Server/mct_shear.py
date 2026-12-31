"""Input faults that make a composite PSC I-girder deck fail in shear: found in an .mct file and corrected in a new one. No MIDAS needed."""
import math, re
from collections import Counter
from mct_tools import numbers
F = lambda l: [x.strip() for x in l.split(',')]; num = lambda x: float(x or 0); ON = ('YES', 'NO')
SHEAR = ('*REBAR-PSC', '*DGN-REBAR-PSC', '*SECTION MANAGER-REBAR', '*SECTION MANAGER-REBAR DESIGN')
CODE = {'22': 'IRC:112-2011', '32': 'IRC:112-2020'}; DROP = {'W', 'WL', 'TPG', 'BRK'}          # not together with the special vehicle, IRC:6 cl. 204.5
def runs(L):
    """[1, 2, 3, 5] as 1to3 5"""
    o = []
    for x in sorted(L):
        if o and x == o[-1][1]+1: o[-1][1] = x
        else: o.append([x, x])
    return ' '.join(str(a) if a == b else '%dto%d' % (a, b) for a, b in o)

class Deck:
    def __init__(s, text):
        s.L = text.replace('\r', '').split('\n'); s.B = {}; k = None
        for i, l in enumerate(s.L):
            q = l.strip()
            if q.startswith('*'): k = q.split(';')[0].split(',')[0].strip().upper(); s.B.setdefault(k, []); continue
            if k and q and not q.startswith(';'): s.B[k].append(i)
        u = F(s.L[s.B['*UNIT'][0]]); s.m = {'M': 1., 'MM': 1000., 'CM': 100.}.get(u[1].upper()); s.kn = {'KN': 1., 'N': 1000.}.get(u[0].upper())
        if not s.m or not s.kn: raise ValueError('Only files in kN or N with m, cm or mm are read, not '+' '.join(u[:2]))
        s.N = {int(f[0]): [num(x)/s.m for x in f[1:4]] for f in map(F, s.rows('*NODE'))}; s.E = {}
        for i in s.B.get('*ELEMENT', []):
            f = F(s.L[i])
            if f[1] == 'BEAM': s.E[int(f[0])] = {'line': i, 'sec': int(f[3]), 'n': (int(f[4]), int(f[5]))}
        s.S = s.sections('*SECTION'); s.G = s.girders()
        if not s.G: raise ValueError('No composite PSC I-girders (section shape CI) with cables were found in this file')
        s.used = {s.E[e]['sec'] for g in s.G for e in g}; x = [s.N[n][0] for l in s.rows('*CONSTRAINT') for n in numbers(F(l)[0]) if n in s.N]; s.span = max(x)-min(x) if x else 0
    def rows(s, k): return [s.L[i] for i in s.B.get(k, [])]
    def sections(s, k):
        """number -> name, tapered or not, lines that start with half the web, half web at I and J in m"""
        o = {}; cur = None
        for i in s.B.get(k, []):
            g = re.match(r'\s*(\d+)\s*,\s*(COMPOSITE|TAPERED|DBUSER|PSC|VALUE|SRC|COMBINED|CONSTRUCT|SOD|STEELGIRDER)\b\s*,([^,]*)', s.L[i], re.I)
            if g: f = F(s.L[i]); cur = o[int(g[1])] = {'name': g[3].strip(), 'taper': g[2].upper() == 'TAPERED', 'ci': f[-1] in ('CI', 'CMP-CI'), 'rows': []}
            elif cur: cur['rows'].append(i)
        for q in o.values():
            r = q.pop('rows')
            if not q['ci']: continue
            r = r[2:] if q['taper'] else r[1:]; q['web'] = [r[j] for j in ((1, 3, 5, 7) if q['taper'] else (1, 3)) if j < len(r)]; w = [num(F(s.L[i])[0])/s.m for i in q['web']]; q['half'] = (w[0], w[2] if q['taper'] else w[0])
        return o
    def girders(s):
        o = []
        for l in s.rows('*TDN-PROFILE'):
            if not re.match(r'\s*NAME\s*=', l, re.I): continue
            e = [x for x in numbers(F(l)[3]) if x in s.E and s.S.get(s.E[x]['sec'], {}).get('ci')]; e.sort(key=lambda x: s.N[s.E[x]['n'][0]][0])
            if e and e not in o: o.append(e)
        return o
    def x(s, e): return tuple(s.N[n][0] for n in s.E[e]['n'])
    def tapers(s):
        """Runs of tapered elements: (elements, [half web wanted at I, J of each])"""
        o = []
        for g in s.G:
            r = []
            for e in g+[None]:
                if e and s.S[s.E[e]['sec']]['taper']: r.append(e); continue
                if r:
                    a, b = s.x(r[0])[0], s.x(r[-1])[1]; p, q = s.S[s.E[r[0]]['sec']]['half'][0], s.S[s.E[r[-1]]['sec']]['half'][1]; o.append((r, [tuple(p+(q-p)*(v-a)/(b-a) for v in s.x(k)) for k in r]))
                r = []
        return o
    def records(s, k):
        """SECT number -> line numbers of its record, first line included"""
        o = {}; c = None
        for i in s.B.get(k, []):
            g = re.match(r'\s*SECT\s*=\s*(\d+)', s.L[i])
            if g: c = o[int(g[1])] = []
            if c is not None: c.append(i)
        return o
    def shear_rows(s, R): return [i for i in R[1:] if F(s.L[i])[0] in ON and len(F(s.L[i])) >= 20]
    def steel(s, k):
        """number -> shear steel in mm2 per mm that the table holds"""
        o = {}
        for n, R in s.records(k).items():
            v = [F(s.L[i]) for i in s.shear_rows(R)]; o[n] = min((num(f[3])/num(f[1]) if f[0] == 'YES' and num(f[1]) else 0) for f in v)*1000/s.m if v else 0
        return o
    def lanes(s):
        veh = {}; case = {}; o = {}; c = None
        for l in s.rows('*MVLDCASE(ID)'):
            f = F(l)
            if re.match(r'NAME\s*=', f[0], re.I): c = f[0].split('=', 1)[1].strip(); continue
            for n in f[4:]: veh[n] = f[3]; case[n] = c
        own = {F(l)[0].split('=', 1)[1].strip() for l in s.rows('*VEHICLE') if re.match(r'\s*NAME\s*=', l, re.I) and F(l)[1] == '2'}
        for i in s.B.get('*LINELANE(ID)', []):
            f = F(s.L[i])
            if re.match(r'NAME\s*=', f[0], re.I): n = f[0].split('=', 1)[1].strip(); v = veh.get(n, ''); c = o[n] = {'vehicle': v, 'case': case.get(n), 'kind': '70R' if '70R' in v else 'A' if v.replace(' ', '').upper() == 'CLASSA' else 'SV' if v in own and re.search(r'special|\bSV\b', v, re.I) else '', 'rows': []}; continue
            c['rows'].append(i)
        for q in o.values():
            f = F(s.L[q['rows'][0]]); e = int(f[0]); q.update(ref=s.N[s.E[e]['n'][0]][1], ecc=num(f[1])/s.m, span=num(f[2]), impact=num(f[3]), by_span=f[4] == '1'); q['y'] = q['ref']-q['ecc']
        return o
    def place(s, q, cw):
        """Nearest place allowed by IRC:6: Class A 0.15 m and 70R 1.2 m clear of the kerb, special vehicle within 0.3 m of the centre"""
        a, b = cw; c = (a+b)/2
        if q['kind'] == 'SV': return min(max(q['y'], c-.3), c+.3)
        d = {'70R': 1.2+2.79/2, 'A': .15+2.3/2}.get(q['kind'])
        return min(max(q['y'], a+d), b-d) if d else q['y']
    def impact(s):
        if not 12 <= s.span <= 45: raise ValueError('Impact 4.5/(6+L) is only used here for spans of 12 to 45 m, not %.2f m' % s.span)
        return round(4.5/(6+s.span), 4)
    def combos(s):
        o = []; c = None
        for i in s.B.get('*LOADCOMB', []):
            t = s.L[i].strip()
            if re.match(r'NAME\s*=', t, re.I): r = t.split('=', 1)[1]; n = r[:r.index('"', 1)+1] if r.startswith('"') else r.split(',')[0]; c = {'name': n.strip(), 'head': F(r[len(n)+1:]), 'items': [], 'at': i, 'end': i}; o.append(c)
            else: f = F(t); c['items'] += [f[j:j+3] for j in range(0, len(f)-2, 3)]; c['end'] = i
        return o

def check(d, cw=None):
    """[{point, where, found, needed}]"""
    o = []; add = lambda p, w, f, n: o.append({'point': p, 'where': w, 'found': f, 'needed': n}); LN = d.lanes(); I = d.impact()
    for n, q in LN.items():
        if q['kind'] in ('70R', 'A') and not q['by_span'] and abs(q['impact']-I) > .001: add('impact factor', 'lane '+n, 'impact %g, so the load is multiplied by %g' % (q['impact'], 1+q['impact']), '%g, the added part for span %.2f m (IRC:6 cl. 208)' % (I, d.span))
        if q['kind'] == 'SV' and (q['by_span'] or not 0 < q['impact'] <= .001): add('special vehicle impact', 'lane '+n, 'span %g, impact %g: MIDAS adds its own impact' % (q['span'], q['impact']), 'no impact: 0.0001 without a span')
        if cw and abs(d.place(q, cw)-q['y']) > .002: add('lane position', 'lane '+n, 'centre line at y = %.3f m' % q['y'], 'y = %.3f m' % d.place(q, cw))
    sv = {q['case'] for q in LN.values() if q['kind'] == 'SV'}; C = d.combos()
    for c in C:
        k = [x[1] for x in c['items'] if x[0] == 'MV']
        if set(k) & sv and set(k)-sv: add('special vehicle factor', '%s combination %s' % (c['head'][0], c['name']), 'in one envelope with the other vehicles, so it gets their factor', 'its own envelope: 1.15 ULS, 1.0 rare, no wind, braking or temperature gradient (IRC:6 cl. 204.5)')
    for r, W in d.tapers():
        for e, w in zip(r, W):
            h = d.S[d.E[e]['sec']]['half']
            if max(abs(h[0]-w[0]), abs(h[1]-w[1])) > .0006: add('web taper', 'element %d, section %d' % (e, d.E[e]['sec']), 'web %.0f to %.0f mm' % (h[0]*2000, h[1]*2000), '%.0f to %.0f mm' % (w[0]*2000, w[1]*2000))
    T = {k: d.steel(k) for k in SHEAR if k in d.B}
    for k, v in T.items():
        z = sorted(n for n in d.used if not v.get(n))
        if z: add('stirrups missing', k, 'no shear steel for sections '+runs(z), 'the same stirrups in every table')
    st = {int(re.match(r'\s*SEC\s*=\s*(\d+)', l)[1]) for l in d.rows('*CPOSECT4CS') if re.match(r'\s*SEC\s*=', l)}; z = d.used-st
    if st and z: add('stage composite data missing', '*CPOSECT4CS', 'sections '+runs(z), 'girder and slab as two parts in the stages')
    v = {n: max(t.get(n, 0) for t in T.values()) for n in d.used} if T else {}; mn = min(min(d.S[n]['half']) for n in d.used); mid = [v[n] for n in d.used if v and not d.S[n]['taper'] and d.S[n]['half'][0] < mn+.001]; end = [v[n] for n in d.used if v and (d.S[n]['taper'] or d.S[n]['half'][0] > mn+.001)]
    if mid and end and min(end) < max(mid)*.999: add('stirrups the wrong way round', 'end and taper zones', 'least %.2f mm2/mm near the ends, %.2f in the middle' % (min(end), max(mid)), 'at least as much near the ends, where shear is highest')
    for n in sorted(d.used):
        if v and v[n] > 8.05: add('stirrups cannot be built', 'section %d' % n, '%.2f mm2/mm' % v[n], 'more than four legs of 16 mm at 100 mm: use real legs, bar and spacing')
    P = d.rows('*PSC-DGN-PARAM')
    if P and F(P[0])[0] == '22': add('design code', '*PSC-DGN-PARAM', CODE['22'], CODE['32'])
    G = {e for g in d.G for e in g}; have = {}
    for l in d.rows('*PSC-SHEAR-CONNECTOR'):
        f = F(l)
        if len(f) == 10: have.update({e: f for e in numbers(f[0])})
    if G-set(have): add('slab joint', '*PSC-SHEAR-CONNECTOR', 'no joint steel for elements '+runs(G-set(have)), 'stirrups carried into the slab plus dowels')
    z = [e for e in G if e in have and int(have[e][2]) < 2]
    if z: add('slab joint surface', '*PSC-SHEAR-CONNECTOR', 'very smooth or smooth for %d elements' % len(z), 'rough (3 mm at 40 mm, IRC:112 cl. 10.3.4), and roughened on site')
    return o

def correct(text, cw, end, mid, dowel_end, dowel_mid):
    """end, mid = (legs, bar mm, pitch mm) of the stirrups; dowel_* the same for extra bars across the slab joint. Returns (new text, report)"""
    d = Deck(text); before = check(d, cw); L = d.L; did = []; rate = lambda q: q[0]*math.pi*q[1]**2/4/q[2]; m = d.m; g6 = lambda v: '%.6g' % v
    # sections in use without data: take the unused twin with the same name that has them
    R = {k: d.records(k) for k in SHEAR if k in d.B}; stage = {int(re.match(r'\s*SEC\s*=\s*(\d+)', l)[1]) for l in d.rows('*CPOSECT4CS') if re.match(r'\s*SEC\s*=', l)}
    whole = lambda n: all(n in r for r in R.values()) and (not stage or n in stage); swap = {}
    for n in sorted(d.used):
        if whole(n): continue
        t = [k for k, q in d.S.items() if k != n and q['name'] == d.S[n]['name'] and q['ci'] and q['taper'] == d.S[n]['taper'] and whole(k) and k not in d.used and k not in swap.values()]
        if not t: raise ValueError('Section %d has no reinforcement or stage data, and no unused section of the same name has it. Enter it in MIDAS first.' % n)
        if any(abs(a-b) > 1e-6 for a, b in zip(d.S[n]['half'], d.S[t[0]]['half'])): raise ValueError('Sections %d and %d have the same name but another web' % (n, t[0]))
        swap[n] = t[0]
    for e, q in d.E.items():
        if q['sec'] in swap: f = L[q['line']].split(','); f[3] = ('%d' % swap[q['sec']]).rjust(len(f[3])); L[q['line']] = ','.join(f); q['sec'] = swap[q['sec']]
    d.used = {swap.get(n, n) for n in d.used}
    if swap: did.append('Elements of sections %s use the twin sections %s, which have reinforcement and stage data' % (runs(swap), runs(swap.values())))
    # one straight taper
    cnt = Counter(q['sec'] for q in d.E.values()); D = {k: d.sections(k) for k in ('*SECTION', '*DGN-SECT') if k in d.B}; k_ = 0
    for r, W in d.tapers():
        for e, w in zip(r, W):
            n = d.E[e]['sec']
            if max(abs(a-b) for a, b in zip(d.S[n]['half'], w)) < .0006: continue
            if cnt[n] > 1: raise ValueError('Tapered section %d is used by %d elements, so its web cannot be set for one of them' % (n, cnt[n]))
            for q in D.values():
                if n in q:
                    for i, v in zip(q[n]['web'], (w[0], w[0], w[1], w[1])): p, t = L[i].split(',', 1); L[i] = re.match(r'\s*', p)[0]+g6(v*m)+','+t
            k_ += 1
    if k_: did.append('Web of %d tapered elements set to one straight taper' % k_)
    d.S = d.sections('*SECTION'); mn = min(min(d.S[n]['half']) for n in d.used); middle = {n for n in d.S if d.S[n]['ci'] and not d.S[n]['taper'] and d.S[n]['half'][0] < mn+.001}
    # stirrups in all tables; records without bars take those of a section with the same place in the taper
    new = {}
    for k, r in R.items():
        bars = lambda n: [i for i in r[n][1:] if i not in d.shear_rows(r[n])]; empty = [n for n in d.used if n in r and len(bars(n)) <= (1 if 'MANAGER' in k else 0)]
        for n in empty:
            t = min((q for q in d.used if q in r and q not in empty and d.S[q]['taper'] == d.S[n]['taper'] and all(abs(a-b) < .001 for a, b in zip(d.S[q]['half'], d.S[n]['half']))), default=None)
            if t: new[r[n][0]] = [re.sub(r'(SECT\s*=\s*)\d+', r'\g<1>%d' % n, L[r[t][0]])]+[L[i] for i in r[t][1:]]; new.update({i: None for i in r[n][1:]}); did.append('%s: section %d had no bars, those of section %d copied' % (k, n, t))
    def steel(l, n):
        q = mid if n in middle else end; f = F(l); z = 'MANAGER' in key; f[:4] = ['YES', g6(q[2]/1000*m), '90', g6(q[0]*math.pi*q[1]**2/4/1e6*m*m)]; f[4:10] = ['NO', '0', '90', '0', '0', '1'] if z else ['NO', '', '', '', '', '']
        if f[17] != 'YES' or not num(f[18]): f[17:20] = ['YES', g6(.04*m), 'YES']
        return re.match(r'\s*', l)[0]+', '.join(f)
    for key, r in R.items():
        for n, q in r.items():
            if n not in d.S or not d.S[n]['ci']: continue
            for i in d.shear_rows(q):
                if new.get(i, 0) is not None: L[i] = steel(L[i], n)
            if new.get(q[0]): new[q[0]] = [steel(l, n) if F(l)[0] in ON and len(F(l)) >= 20 else l for l in new[q[0]]]
    if R: did.append('Stirrups in %d tables: %d legs of %g mm at %g mm near the ends and in the tapers, %d legs of %g mm at %g mm between them' % ((len(R),)+tuple(end)+tuple(mid)))
    # slab joint
    G = {e for g in d.G for e in g}; ME = {e for e in G if d.E[e]['sec'] in middle}; J = {}
    if '*PSC-SHEAR-CONNECTOR' not in d.B: raise ValueError('The file has no *PSC-SHEAR-CONNECTOR block. Enter one shear connector in MIDAS and export again.')
    old = d.B['*PSC-SHEAR-CONNECTOR']; row = []
    if any(len(F(L[i])) != 10 for i in old): raise ValueError('The *PSC-SHEAR-CONNECTOR lines are not in the IRC form')
    for E_, q, w in ((G-ME, end, dowel_end), (ME, mid, dowel_mid)):
        a = (rate(q)+rate(w))*1000; J['ends' if q is end else 'middle'] = round(a); A = g6(a/1e6*m*m if m == 1 else a*(m/1000)**2); fy = g6(500*1000*d.kn/m/m); row.append('   %s, YES, 2, 2, 90, 90, %s, %s, %s, %s' % (runs(E_), A, A, fy, fy))
    if old: new.update({i: None for i in old}); new[old[0]] = row
    did.append('Slab joint: rough surface, %d mm2/m near the ends and %d mm2/m between, fy 500' % (J['ends'], J['middle']))
    # lanes
    I = d.impact()
    for n, q in d.lanes().items():
        y = d.place(q, cw); e_ = q['ref']-y
        if not q['kind']: continue
        for i in q['rows']:
            f = L[i].split(',')
            for j in range(0, len(f)-5, 6): f[j+1] = ' '+g6(e_*m); f[j+2] = ' 0'; f[j+3] = ' '+(g6(I) if q['kind'] != 'SV' else '0.0001'); f[j+4] = ' 0'
            L[i] = ','.join(f)
        did.append('Lane %s: centre line y %.3f to %.3f m, impact %s' % (n, q['y'], y, '%g to %g' % (q['impact'], I) if q['kind'] != 'SV' else 'none'))
    # special vehicle on its own
    C = d.combos(); sv = {q['case'] for q in d.lanes().values() if q['kind'] == 'SV'}; ty = {F(l)[0]: F(l)[1] for l in d.rows('*STLDCASE')}; add = []
    def lines(name, head, it): t = ['%s, %s, %s' % tuple(x) for x in it]; return ['   NAME=%s, %s' % (name, ', '.join(head))]+['        '+', '.join(t[i:i+3]) for i in range(0, len(t), 3)]
    for c in C:
        k = [x for x in c['items'] if x[0] == 'MV' and x[1] in sv]
        if not k or len(k) == len(c['items']): continue
        tab = c['head'][0]; P = 'CB' if tab == 'GEN' else 'CBC'; env = 'LIVE LOAD SV'; T = [q for q in C if q['head'][0] == tab]
        if any(q['name'] == env for q in T): raise ValueError('A combination "%s" is there already' % env)
        c['items'] = [x for x in c['items'] if x not in k]; new.update({i: None for i in range(c['at'], c['end']+1)}); new[c['at']] = lines(c['name'], c['head'], c['items'])+lines(env, c['head'], k); own = []
        use = [q for q in T if any(x[1] == c['name'] and x[0] == P for x in q['items'])]; dead = lambda q: sum(num(x[2]) for x in q['items'] if ty.get(x[1]) == 'D')
        for q in T:                                                        # envelopes that hold combinations with the usual traffic
            w = [u for u in use if any(x[0] == P and x[1] == u['name'] for x in q['items'])]
            if q['head'][3] != '1' or not w: continue
            sls = tab == 'CONC' and w[0]['head'][1] == 'SERVICE'; name = 'RARE-SV' if sls else 'BASIC-SV'; b = max(w, key=lambda u: (dead(u), num(next(x[2] for x in u['items'] if x[1] == c['name']))))
            it = [[x[0], x[1], x[2]] for x in b['items'] if x[1] != c['name'] and ty.get(x[1]) not in DROP]+[[P, env, '1' if sls else '1.15']]
            if name not in own: own.append(name); new.setdefault(q['at'], [L[q['at']]]); new[q['at']] = lines(name, b['head'], it)+new[q['at']]
            new[q['end']] = (new.get(q['end']) or [L[q['end']]])+['        %s, %s, 1' % (P, name)]
        did.append('%s: special vehicle taken out of "%s" into %s' % (tab, c['name'], ' and '.join(own) or 'its own envelope'))
    P = d.B.get('*PSC-DGN-PARAM')
    if P and F(L[P[0]])[0] == '22': L[P[0]] = L[P[0]].replace('22', '32', 1); did.append('PSC design code %s to %s' % (CODE['22'], CODE['32']))
    # several additions can meet on one line, so everything is put together at the end
    o = []
    for i, l in enumerate(L):
        if i not in new: o.append(l)
        elif new[i] is not None: o += new[i]
    t = '\n'.join(o); left = check(Deck(t), cw); return t, {'faults_before': before, 'changes': did, 'faults_left': left, 'joint_steel_mm2_per_m': J, 'impact': I, 'bearing_span_m': round(d.span, 3)}

def missing_dead(d):
    """Load cases of the type construction stage load that no combination holds, neither as a static case nor through the stage results (DL, Erection Load n, Dead Load)"""
    C = [F(l)[:2] for l in d.rows('*STLDCASE')]; twin = {n.upper() for n, t in C if t != 'CS'}          # "CS Wet slab" beside a static "Wet slab" is only the copy for the stages
    own = {v[2].upper(): v[0].upper() for v in map(F, d.rows('*STAGE-CTRL')) if len(v) > 2 and re.match(r'(DL|ERECTION LOAD \d+)$', v[0], re.I)}; held = {b.upper() for l in d.rows('*LOADCOMB') if '=' not in l for a, b in zip(F(l)[::3], F(l)[1::3]) if a.upper() == 'CS'}
    return [n for n, t in C if t == 'CS' and not n.upper().startswith('PREST') and not (n.upper().startswith('CS ') and n[3:].upper() in twin) and own.get(n.upper(), 'DEAD LOAD') not in held]
