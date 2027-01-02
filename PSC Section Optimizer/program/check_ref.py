"""Checks a file written by ref_mct.py by reading its text again: first against the 30 m reference (commands, order, names, load layout, stages, combinations), then on its own
(nodes, elements, groups, sections, cables in the concrete, lanes at the kerb), then with a small 3D frame solution (reactions = loads, no mechanism).
It cannot replace the import in MIDAS Civil NX.       python check_ref.py FILE.mct"""
import math, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); TEMPLATE = os.path.join(HERE, 'ref_30m.mct')
LOADS = ('*ELTEMPER', '*BSTEMPER', '*BEAMLOAD', '*SELFWEIGHT', '*TDN-PRESTRESS')
def read(t):
    """[(command, load case or '', data lines with continuation joined)] and the raw order"""
    o = []; case = ''; pend = ''
    for l in t.replace('\r', '').split('\n'):
        if l.startswith('*'):
            k = l.split(';')[0].strip()
            if k.startswith('*USE-STLD'): case = k.split(',', 1)[1].strip(); o.append(('*USE-STLD', case, [])); continue
            o.append((k, case if k in LOADS else '', [])); pend = ''; continue
        l = l.split(';')[0].rstrip()
        if not l.strip() or not o: continue
        if l.endswith('\\'): pend += l[:-1]+' '; continue
        o[-1][2].append(pend+l); pend = ''
    return o
F = lambda l: [x.strip() for x in l.split(',')]
def ids(t):
    r = []
    for p in t.split():
        a, _, b = p.partition('to'); r += range(int(a), int(b or a)+1)
    return r
def table(B):
    """the blocks that are used again and again, as dictionaries"""
    D = {(k, c): d for k, c, d in B}; g = lambda k, c='': D[k, c]; T = {'D': D}
    T['node'] = {int(v[0]): tuple(map(float, v[1:4])) for v in map(F, g('*NODE'))}; T['el'] = {int(v[0]): (int(v[2]), int(v[3]), int(v[4]), int(v[5])) for v in map(F, g('*ELEMENT'))}; T['group'] = {v[0]: (ids(v[1]), ids(v[2])) for v in map(F, g('*GROUP'))}
    sec = {}; cur = None
    for l in g('*SECTION'):
        v = F(l)
        if re.match(r'\s*\d+, (COMPOSITE|TAPERED|DBUSER)', l): cur = int(v[0]); sec[cur] = dict(type=v[1], name=v[2], rows=[v]); continue
        sec[cur]['rows'].append([x for x in v if x])
    for i, s in sec.items():
        r = s['rows']
        if s['type'] == 'DBUSER': k = r[0].index('SB'); s['h'], s['b'], s['off'] = float(r[0][k+2]), float(r[0][k+3]), r[0][3:10]; continue
        pl = [[float(x) for x in v] for v in r[1:] if v and all(re.fullmatch(r'-?[\d.]+(e[-+]?\d+)?', x) for x in v)]; z = [v for v in pl if len(v) in (9, 10)]; w = [v for v in pl if len(v) == 7]
        s['end'] = [(z[k][-9:], w[k]) for k in range(0, len(z), 2)]; j = ' '.join(', '.join(v) for v in r); m = re.search(r'1, 0, ([\d.]+), ([\d.]+), 0, 1, 1, 0\.2, 0\.2, 1, NO', j); s['slab'] = (float(m[1]), float(m[2]))
    T['sec'] = sec; return T
def outline(e):
    """half widths of a girder section: [(depth below girder top, half width)]"""
    (a, b, _, _, w, c, _, _, t), v = e; return [(0, v[1]), (a, v[1]), (a+b, v[0]), (a+b+w, v[0]), (a+b+w+c, v[4]), (a+b+w+c+t, v[4])]
def loads(T, case):
    return [F(l) for l in T['D'].get(('*BEAMLOAD', case), [])]

def compare(B, R):
    """against the reference: errors, and what is different on purpose"""
    bad, info = [], []; o = [(k, c) for k, c, _ in B]; r = [(k, c) for k, c, _ in R]
    if o != r: bad.append('commands or their order differ: '+str([x for x in zip(o, r) if x[0] != x[1]][:3]))
    for (k, c, d), (_, _, e) in zip(B, R):
        if d == e: continue
        info.append(k+(' '+c if c else '')); shape = lambda x: {len(F(l)) for l in x}
        if k in ('*NODE', '*ELEMENT', '*GROUP', '*MATERIAL', '*SECTION', '*DGN-SECT', '*ELASTICLINK', '*RIGIDLINK', '*CONSTRAINT', '*REBAR-PSC', '*DGN-REBAR-PSC', '*ELTEMPER', '*BSTEMPER', '*BEAMLOAD', '*TDN-PRESTRESS', '*TDN-PROFILE', '*TDN-PROPERTY', '*CPOSECT4CS', '*PSC-SHEAR-CONNECTOR', '*SECTION MANAGER-REBAR', '*SECTION MANAGER-REBAR DESIGN', '*COMP-GEN-SECT-PSC-DESIGN', '*SECT-COLOR', '*DGN-MATL') and not shape(d) <= shape(e): bad.append('%s %s: rows with %s fields, the reference has %s' % (k, c, sorted(shape(d)-shape(e)), sorted(shape(e))))
    fixed = ('*VERSION', '*PRODUCT-SOLVER-TYPE', '*UNIT', '*STRUCTYPE', '*REBAR-MATL-CODE', '*BNDR-GROUP', '*MATL-COLOR', '*STLDCASE', '*DGN-STEEL', '*DGN-CONC', '*LOADTOMASS', '*EIGEN-CTRL', '*SELFWEIGHT', '*SFUNCTION', '*SPLDCASE', '*STAGE-CTRL', '*MVLDCODE', '*VEHICLE', '*STAGE-COLOR', '*LC-COLOR', '*ANAL-CTRL', '*PSC-DGN-PARAM')
    bad += ['%s must be the same as in the reference' % k for k in fixed if any(x.startswith(k+' ') or x == k for x in info)]
    T, Q = table(B), table(R)
    if '*SFUNCTION' in info:                                  # another earthquake zone: same block with the values of that zone
        z = {'II': .1, 'III': .16, 'IV': .24, 'V': .36}; m = re.match(r'\s*FUNC=(IRC6-ZONE-(\w+)),.*I=([\d.]+), R=([\d.]+)', T['D']['*SFUNCTION', ''][0]); bad = [x for x in bad if not x.startswith(('*SFUNCTION', '*SPLDCASE'))]
        if not m or abs(float(F(T['D']['*SFUNCTION', ''][2])[1])-1.25*z[m[2]]*float(m[3])/float(m[4])) > 1e-4 or [l.replace(m[1], 'IRC6-ZONE-IV') for l in T['D']['*SPLDCASE', '']] != Q['D']['*SPLDCASE', '']: bad.append('spectrum or spectrum cases')
    nl = len(T['D']['*MVLDCASE(ID)', ''])//2
    if nl == 6 and T['D']['*LOADCOMB', ''] != Q['D']['*LOADCOMB', '']: bad.append('load combinations differ from the reference')
    st = lambda t: [re.sub(r'(PS-\d+, [\d.]+(, )?)+', 'PS', l) for l in t['D']['*STAGE', ''] if 'STEP=' not in l]
    if st(T) != st(Q): bad.append('construction stages differ from the reference')
    lay = lambda t, c: {(v[2], v[3], v[5] if v[5] == 'NO' else ','.join(v[5:8]), v[-7]) for v in loads(t, c)}
    for (k, c) in Q['D']:
        if k == '*BEAMLOAD' and lay(T, c) != lay(Q, c): bad.append('%s: type, direction, eccentricity or group differs from the reference: %s' % (c, lay(T, c)))
    return bad, info
def check(t, ref=None):
    reviewed = t.startswith('; PSC reviewed loads v1')
    if reviewed and ref is None:
        from ref_mct import Blocks
        from reviewed_loads import prepare_template
        template = Blocks()
        prepare_template(template)
        ref = template.text()
    B, R = read(t), read(ref or open(TEMPLATE, encoding='cp1252').read()); bad, info = compare(B, R); T = table(B); err = bad.append; N, E, G, sec = T['node'], T['el'], T['group'], T['sec']; D = T['D']
    def need(c, m):
        if not c: err(m)
    need(all(ord(c) < 128 for c in t), 'non-ASCII character'); need(not any(re.search(r'\b(nan|inf|None)\b|np\.float', l) for _, _, d in B for l in d), 'nan, inf or None in the file'); need(t.rstrip().endswith('*ENDDATA'), 'no *ENDDATA')
    # nodes and elements
    pos = {}
    for i, p in N.items(): need(p not in pos, 'nodes %s and %d at the same place' % (pos.get(p), i)); pos[p] = i
    need(sorted(N) == list(range(1, len(N)+1)) and sorted(E) == list(range(1, len(E)+1)), 'numbers are not continuous'); need(all(a in N and b in N and a != b for _, _, a, b in E.values()), 'an element without its nodes')
    need(len({frozenset(e[2:]) for e in E.values()}) == len(E), 'two elements between the same nodes'); mats = {int(F(l)[0]) for l in D['*MATERIAL', '']}; need({e[0] for e in E.values()} <= mats and {e[1] for e in E.values()} <= set(sec), 'material or section missing')
    gird = {}; strip = []; dia = []
    for i, (m, s, a, b) in E.items():
        p, q = N[a], N[b]; need(p[2] == q[2], 'element %d is not level' % i)
        if p[1] == q[1]: gird.setdefault(p[1], []).append(i); need(m == 1 and sec[s]['type'] != 'DBUSER' and q[0] > p[0], 'girder element %d: material, section or direction' % i)
        else: need(p[0] == q[0], 'element %d is skew' % i); (dia if s == 5 else strip).append(i); need(m == (1 if s == 5 else 5), 'cross element %d: material' % i)
    Y = sorted(gird); n = len(Y); S = N[E[gird[Y[0]][-1]][3]][0]+525; sp = Y[1]-Y[0]; W = sp*n; X = sorted({N[E[e][2]][0] for e in gird[Y[0]]}|{S-525}); zt = N[E[1][2]][2]; H = sec[1]['slab'][1]+sum(sec[1]['end'][0][0]); ts = sec[1]['slab'][1]
    for y in Y: l = gird[y]; need(l == list(range(l[0], l[-1]+1)) and all(E[a][3] == E[b][2] for a, b in zip(l, l[1:])) and N[E[l[0]][2]][0] == 525 and N[E[l[-1]][3]][0] == S-525, 'girder at y = %g is not one line from 525 to %g' % (y, S-525))
    xs = sorted({N[E[e][2]][0] for e in strip}); lines = sorted({N[E[e][k]][1] for e in strip for k in (2, 3)}); need(lines == [-sp/2, -sp/2+450, *Y, Y[-1]+sp/2-450, Y[-1]+sp/2], 'lines across the deck: %s' % lines); need(len(strip) == len(xs)*(len(lines)-1), 'a slab strip is missing')
    need(sorted({N[E[e][2]][0] for e in dia}) == [900, S/2, S-900] and len(dia) == 3*(n-1), 'diaphragms not at the bearings and midspan'); g = np.diff(xs[1:-1]); need(len(g) % 2 == 1 and g.max()-g.min() <= 1.001 and abs(sec[7]['b']-g.mean()) <= 1, 'slab strips are not evenly spaced or their width is not the spacing'); need(all(abs(x-v) > (200 if x in xs[1:-1] else 60) for x in xs for v in (900, 1725, 3225, S/2)), 'a strip stands on another line')
    if xs[0] != 525:                                          # deck flush with the girder ends: strips side by side from end to end, each in the middle of its line
        need(all(sec[k]['off'] == ['CT']+['0']*6 and sec[k]['h'] == ts for k in (7, 8, 9)) and {E[e][1] for e in strip if N[E[e][2]][0] == xs[0]} == {8} and {E[e][1] for e in strip if N[E[e][2]][0] == xs[-1]} == {9}, 'section or offset of the end strips')
        r = [(x-sec[k]['b']/2, x+sec[k]['b']/2) for x, k in zip(xs, [8]+[7]*(len(xs)-2)+[9])]; need(abs(r[0][0]-525) < .6 and abs(r[-1][1]-(S-525)) < .6 and all(abs(a[1]-b[0]) < 1.6 for a, b in zip(r, r[1:])), 'the deck strips do not run from girder end to girder end without gaps: %s' % r[:3])
    else: need('*NODE' not in info, 'the end strips stand on the girder ends, so the deck runs past the girders')
    need(sec[7]['h'] == ts and abs(sec[5]['h']-(H-ts-200)) < .01 and float(sec[5]['off'][6]) == -ts, 'strip or diaphragm size')
    # bearings
    top = [int(F(l)[2]) for l in D['*RIGIDLINK', '']]; lk = [F(l) for l in D['*ELASTICLINK', '']]; need(len(top) == len(lk) == 2*n and ids(F(D['*CONSTRAINT', ''][0])[0]) == list(range(1, 2*n+1)), 'bearings')
    for l in D['*RIGIDLINK', '']: a, b = N[int(F(l)[0])], N[int(F(l)[2])]; need(a[:2] == b[:2] and a[0] in (900, S-900) and abs(b[2]-(zt-(H-200))) < .01, 'rigid link %s' % l)
    for v in lk: a, b = N[int(v[1])], N[int(v[2])]; need(a[:2] == b[:2] and abs(a[2]-b[2]-300) < .01, 'elastic link %s' % v[0])
    need(sum(v[12] == '1e+06' and v[13] == '1e+06' for v in lk) == 1, 'not exactly one fixed bearing')
    if reviewed:
        attached = {i for _, _, a, b in E.values() for i in (a, b)}
        attached.update(int(v[k]) for v in lk for k in (1, 2))
        need(attached == set(N), 'unconnected or missing deck/bearing nodes')
        for x in xs:
            ends = [(E[e][2], E[e][3]) for e in strip if N[E[e][2]][0] == x]
            row = sorted((i for i, pt in N.items() if pt[0] == x and pt[2] == zt),
                         key=lambda i: N[i][1])
            need({frozenset(pair) for pair in ends} ==
                 {frozenset(pair) for pair in zip(row, row[1:])}
                 and len(row) == n + 4, 'disconnected slab strip at %g mm' % x)
        mat = next(F(l) for l in D['*MATERIAL', ''] if F(l)[0] == '5')
        need(float(mat[10]) > 0 and float(mat[13]) == 0 and float(mat[14]) == 0,
             'strip material must retain stiffness and have zero weight and mass')
    # groups
    el = lambda k: set(G[k][1]); need(el('CS-1.Superstructure') == {e for l in gird.values() for e in l} and el('CS-3. Cross beam') == set(strip) == el('CR beam. moving') and el('CS-2. Diapgharm') == set(dia), 'element groups'); need(all({N_ for e in G[k][1] for N_ in E[e][2:]} <= set(G[k][0]) for k in G), 'a group without the nodes of its elements'); need(set(range(1, 4*n+1)) <= set(G['CS-1.Superstructure'][0]), 'bearing nodes not in stage 1')
    # loads
    ge = sorted(e for l in gird.values() for e in l); out = sorted(gird[Y[0]]+gird[Y[-1]]); tot = {}
    for (k, c), d in D.items():
        if k == '*BEAMLOAD':
            v = [F(l) for l in d]; need(sorted(int(x[0]) for x in v) == (out if c == 'SIDL CB.1' else ge), '%s: elements' % c); i = 11 if v[0][5] == 'YES' else 10; need(len({x[i+1] for x in v}) == 1 and all((x[i], x[i+2]) == ('0', '1') for x in v), '%s: load not uniform' % c)
            tot[c] = sum(float(x[i+1])*(N[E[int(x[0])][3]][0]-N[E[int(x[0])][2]][0]) for x in v)
    need(all(float(v[8]) == (sp/2-225)*(-1 if int(v[0]) in gird[Y[0]] else 1) for v in loads(T, 'SIDL CB.1')), 'barrier not 225 mm from the deck edge'); need(abs(tot['WET CONC.']/(W*(S-1050)*(ts+30)*26e-9)+1) < 1e-4 and abs(tot['SIDL WC.1']/(W*(S-1050)*65*22e-9)+1) < 1e-4, 'slab or wearing coat load')
    for c in ('Temp. Rise', 'Temp. Fall'): need([int(F(l)[0]) for l in D['*ELTEMPER', c]] == ge, c)
    for c in ('+ve TPG', '-ve TPG'):
        r = [F(l) for l in D['*BSTEMPER', c]]; h = [v for v in r if v[1] == 'LZ']; need([int(v[0]) for v in h] == ge, c+': elements'); k = int(h[0][3]); p = [(float(v[7]), float(v[9])) for v in r[1:1+k]]; need(p[0][0] == 0 and abs(p[-1][1]-H) < .01 and all(a[1] == b[0] for a, b in zip(p, p[1:])), c+': heights')
    # sections along the girder: no jump in the web, taper pieces join
    for y in Y:
        w = [(sec[E[e][1]]['end'][0][1][0], sec[E[e][1]]['end'][-1][1][0]) for e in gird[y]]; need(all(a[1] == b[0] for a, b in zip(w, w[1:])), 'web jumps along the girder at y = %g: %s' % (y, w)); need(w == [(b, a) for a, b in reversed(w)], 'girder not symmetrical')
    use = {E[e][1] for e in ge}; cs = [l for l in D['*CPOSECT4CS', ''] if 'SEC=' in l]; need(use <= {int(re.search(r'SEC=(\d+)', l)[1]) for l in cs} and len(cs) == len(set(cs)), 'stage sections')
    # bars and cables in the concrete
    bars = {}
    for l in D['*REBAR-PSC', '']:
        m = re.search(r'SECT=(\d+)', l)
        if m: cur = int(m[1]); bars[cur] = []
        elif F(l)[0] in 'IJ': v = F(l); bars[cur].append((v[0], v[1], float(v[4])-sp/2, float(v[6])))
    need(use <= set(bars), 'a girder section has no bars'); far = []
    half = lambda e, z: float(np.interp(z-ts, *zip(*outline(e)))) if 0 <= z-ts <= H-ts else -1
    for i, r in bars.items():
        for e, d, y, z in r: k = sec[i]['end'][0 if e == 'I' else -1]; far.append((half(k, z)-abs(y), i, e, d, round(y), round(z)))
    w = [v for v in far if v[0] < 20]; same = '*REBAR-PSC' not in info
    if w and not same: err('bars outside the concrete: %s' % w[:4])
    if w and same: info.append('(the reference itself has %d bars outside the concrete, kept as they are)' % len(w))
    cab = {}; cur = None; dia_ = float(F(D['*TDN-PROPERTY', ''][0])[4])
    for l in D['*TDN-PROFILE', '']:
        if 'NAME=' in l: cur = F(l)[0][5:]; cab[cur] = dict(el=ids(F(l)[3]), Y=[], Z=[])
        m = re.match(r'\s*([YZ])=([^,]+), ([^,]+), (\w+)', l)
        if m: cab[cur][m[1]].append((float(m[2]), float(m[3]), m[4]))
    need(sorted(F(l)[0] for l in D['*TDN-PRESTRESS', 'PREST.-LOAD.2']) == sorted(cab) and len({(c['el'][0]) for c in cab.values()}) == n, 'cables without force or girder'); xg = np.linspace(0, S-1050, 241); cov, gap = 1e9, 1e9
    for y in Y:
        c = [v for v in cab.values() if v['el'] == gird[y]]; need(len(c) == len(cab)//n, 'cables of the girder at y = %g' % y); zz = []; yy = []
        for v in c:
            need(v['Z'][0][0] == 0 and abs(v['Z'][-1][0]-(S-1050)) < .01, 'cable length'); zz.append(-curve(v['Z'], xg)); yy.append(curve(v['Y'], xg))
        for z, y_ in zip(zz, yy):
            for x, a, b in zip(xg, z, y_):
                e = next(e for e in gird[y] if N[E[e][2]][0]-525 <= x+1e-6 and x <= N[E[e][3]][0]-525+1e-6); k = sec[E[e][1]]['end']; u = (x+525-N[E[e][2]][0])/(N[E[e][3]][0]-N[E[e][2]][0]); w = min(half(k[0], a+s_) +u*(half(k[-1], a+s_)-half(k[0], a+s_)) for s_ in (-dia_/2, 0, dia_/2)); cov = min(cov, w-abs(b)-dia_/2, H-a-dia_/2)
        for i in range(len(zz)):
            for j in range(i): gap = min(gap, float((np.hypot(zz[i]-zz[j], yy[i]-yy[j])-dia_).min()))
    need(cov >= 73, 'cover of a cable %.0f mm' % cov); need(gap >= min(dia_, 50)-1, 'clear gap between cables %.0f mm' % gap)
    # lanes: wheels on the carriageway
    lane = {}; cur = None
    for l in D['*LINELANE(ID)', '']:
        v = F(l)
        if 'NAME=' in l: cur = v[0][5:]; lane[cur] = []; continue
        lane[cur] += [(int(v[i]), float(v[i+1]), float(v[i+3])) for i in range(0, len(v), 6)]
    half_w = {'CA': 1150, '70R': 1395, 'SV': 1500}; clear = {'CA': 150, '70R': 1195, 'SV': 150}; lo, hi = lines[1], lines[-2]
    for k, v in lane.items():
        t_ = k.split()[0]; y = next(y for y in Y if gird[y] == [e for e, _, _ in v]); c = y-v[0][1]; need(len({x[1:] for x in v}) == 1, 'lane %s' % k); need(min(c-lo, hi-c)-half_w[t_] >= clear[t_]-.01, 'lane %s: %.0f mm from the kerb' % (k, min(c-lo, hi-c)-half_w[t_]))
        span_m = (S-1800)/1000
        expected = .25 if t_ == '70R' and span_m <= 12 else 4.5/(6+min(span_m, 45))
        need(v[0][2] == .0001 if t_ == 'SV' else abs(v[0][2]-expected) < 6e-4,
             'lane %s: impact %g' % (k, v[0][2]))
    case = {F(l)[0][5:]: F(m)[4:] for l, m in zip(D['*MVLDCASE(ID)', ''][::2], D['*MVLDCASE(ID)', ''][1::2])}; need(all(x in lane for v in case.values() for x in v) and set(lane) == {x for v in case.values() for x in v}, 'lanes of the moving cases')
    for t_, d in (('CA', 1300), ('70R', 2650)):
        if reviewed and t_ == '70R':
            override = re.search(r'^; PSC lane_70r mm = (.+)$', t, re.M)
            if override:
                d = hi - Y[-1] + float(override[1])
        for side in 'LR': need(any(abs(((hi-c) if side == 'L' else (c-lo))-d) < .01 for c in (next(y for y in Y if gird[y] == [e for e, _, _ in lane[x]])-lane[x][0][1] for x in case[t_+' '+side])), '%s %s: no lane %d mm from the kerb as in the reference' % (t_, side, d))
    for side in 'LR':
        v = [n_ for n_ in case['CA '+side]]; c = [(1 if side == 'L' else -1)*((Y[-1] if side == 'L' else Y[0])-lane[x][0][1]) for x in v]; need(all(a-b >= 3500-.01 for a, b in zip(c, c[1:])), 'Class A lanes %s' % side)
    # combinations use only what exists
    cases = {'ST': {F(l)[0] for l in D['*STLDCASE', '']}, 'MV': set(case), 'RS': {F(l)[0][5:] for l in D['*SPLDCASE', ''] if 'NAME=' in l}, 'CBC': set(), 'CS': {'Dead Load', 'Erection Load', 'Erection Load 1', 'Erection Load 2', 'Erection Load 3', 'Tendon Primary', 'Tendon Secondary', 'Creep Primary', 'Shrinkage Primary', 'Creep Secondary', 'Shrinkage Secondary', 'Summation'}}
    cases['CS'] |= {F(l)[0] for l in D['*STAGE-CTRL', ''] if len(F(l)) >= 3 and F(l)[1] in ('D', 'DC', 'DW', 'USER') and F(l)[2] in cases['ST']}
    for l in D['*LOADCOMB', '']:
        v = F(l)
        if v[0].startswith('NAME='): cases['CBC'].add(v[0][5:]); last = v[0][5:]; continue
        for a, b in zip(v[::3], v[1::3]): need(a in cases and b in cases[a] and b != last, 'combination %s uses %s %s, which does not exist' % (last, a, b))
    # span info, design lists
    sp_ = [int(x) for l in D['*SPAN-INFO', ''] if 'NAME' not in l and 'YES' not in l for x in F(l)[::3] if x]; need(sp_ == ge, '*SPAN-INFO elements'); con = [e for l in D['*PSC-SHEAR-CONNECTOR', ''] for e in ids(F(l)[0])]; need(sorted(con) == ge, 'shear connectors do not cover the girders once')
    if reviewed:
        from reviewed_loads import validate
        bad.extend(validate(T, tot, H))
    for k in ('*PSC-DGN-OPTION', '*PSC-EXPOSURE_CLASS'): need(ids(F(D[k, ''][0])[0]) == ge, k)
    T.update(Y=Y, S=S, gird=gird, strip=strip, dia=dia, lines=lines, xs=xs, H=H, ts=ts, zt=zt, tot=tot, cov=cov, gap=gap, cab=cab)
    return bad, info, T
def curve(p, x):
    """cubic spline through the points: level where the point is marked fixed, no curvature at the ends"""
    p = sorted(p); X = np.array([q[0] for q in p]); Z = np.array([q[1] for q in p]); m = len(X)
    if m == 2: return np.interp(x, X, Z)
    A = np.zeros((m, m)); b = np.zeros(m); h = np.diff(X)
    for i in range(m):
        if len(p[i]) > 2 and p[i][2] == 'YES': A[i, i] = 1; continue
        if i == 0: A[0, :2] = 2, 1; b[0] = 3*(Z[1]-Z[0])/h[0]
        elif i == m-1: A[i, -2:] = 1, 2; b[i] = 3*(Z[-1]-Z[-2])/h[-1]
        else: A[i, i-1:i+2] = h[i], 2*(h[i-1]+h[i]), h[i-1]; b[i] = 3*(h[i]*(Z[i]-Z[i-1])/h[i-1]+h[i-1]*(Z[i+1]-Z[i])/h[i])
    s = np.linalg.solve(A, b); i = np.clip(np.searchsorted(X, x)-1, 0, m-2); t = (x-X[i])/h[i]; return Z[i]*(1+2*t)*(1-t)**2+h[i]*s[i]*t*(1-t)**2+Z[i+1]*t*t*(3-2*t)+h[i]*s[i+1]*t*t*(t-1)

# ------------------------------------------------------------------ 3D frame of the written text, kN and m
class Frame:
    def __init__(g, T):
        N, E, sec = T['node'], T['el'], T['sec']; g.T = T; use = sorted({v for e in E.values() for v in e[2:]}|{int(F(l)[k]) for l in T['D']['*ELASTICLINK', ''] for k in (1, 2)}); g.ix = {v: i for i, v in enumerate(use)}; g.p = {i: np.array(p)/1000 for i, p in N.items()}; M = 6*len(use); K = np.zeros((M, M)); g.M = M; g.k = {}
        EE = {1: 34.312e6, 5: 32.308e6}; rows = {int(F(l)[0]): l for l in T['D']['*MATERIAL', '']}; m = re.search(r'NO, ([\d.]+)\s*$', rows[1]); EE[1] = float(m[1])*1e6
        def prop(s, comp=True):
            """area, Iy, Iz, J and centroid below the node (node at the top, CT); girder + slab, slab as girder concrete"""
            if s['type'] == 'DBUSER': h, b = s['h']/1000, s['b']/1000; a, c = max(h, b), min(h, b); off = (-float(s['off'][6])/1000 if s['off'][4] == '1' and s['off'][5] == '1' else 0) if False else (abs(float(s['off'][6]))/1000); return h*b, b*h**3/12, h*b**3/12, a*c**3*(1/3-.21*c/a*(1-c**4/12/a**4)), h/2+off
            o = []
            for e in s['end']:
                p = [(z/1000, w/1000) for z, w in outline(e)]; zz = np.linspace(0, p[-1][0], 801); zc = (zz[1:]+zz[:-1])/2; dz = zz[1]; b = 2*np.interp(zc, *zip(*p)); B, t = (v/1000 for v in s['slab']); A = (b*dz).sum()+B*t; yc = ((b*dz*(zc+t)).sum()+B*t*t/2)/A; I = (b*dz*(zc+t-yc)**2).sum()+B*t**3/12+B*t*(t/2-yc)**2; J = (b**3*dz)[b < .7].sum()/3+B*t**3/3+((b[b >= .7])*dz).sum()*.02; o.append((A, I, (b**3*dz).sum()/12+t*B**3/12, J, yc))
            return tuple(np.mean(o, axis=0))
        P = {i: prop(s) for i, s in sec.items()}
        for e, (mt, s, i, j) in E.items():
            A, Iy, Iz, J, zc = P[s]; d = g.p[j]-g.p[i]; l = float(np.linalg.norm(d)); q = EE[mt]; k = np.zeros((12, 12))
            for a, b, v in ((0, 6, q*A/l), (3, 9, q/2.4*J/l)): k[np.ix_([a, b], [a, b])] += v*np.array([[1, -1], [-1, 1]])
            for (w, t, sg), EI in (((2, 4, -1), q*Iy), ((1, 5, 1), q*Iz)): r = [w, t, w+6, t+6]; u = np.array([1, sg, 1, sg]); k[np.ix_(r, r)] += EI/l**3*np.array([[12, 6*l, -12, 6*l], [6*l, 4*l*l, -6*l, 2*l*l], [-12, -6*l, 12, -6*l], [6*l, 2*l*l, -6*l, 4*l*l]])*np.outer(u, u)
            x = d/l; R = np.array([x, np.cross([0, 0, 1.], x), [0, 0, 1.]]); O = np.array([[0, -zc, 0], [zc, 0, 0], [0, 0, 0]]); Q = np.zeros((12, 12))
            for h in (0, 6): Q[h:h+3, h:h+3] = R; Q[h:h+3, h+3:h+6] = R@O; Q[h+3:h+6, h+3:h+6] = R
            dd = np.r_[g.d(i), g.d(j)]; K[np.ix_(dd, dd)] += Q.T@k@Q; g.k[e] = (k@Q, dd, l, Q, zc)
        g.sup = []
        for l in T['D']['*RIGIDLINK', '']:
            v = F(l); a, b = int(v[0]), int(v[2]); r = g.p[b]-g.p[a]; B = np.zeros((6, 12)); B[:, 6:] = np.eye(6); B[:, :6] = -np.eye(6); B[:3, 3:6] -= np.array([[0, r[2], -r[1]], [-r[2], 0, r[0]], [r[1], -r[0], 0]]); q = np.r_[g.d(a), g.d(b)]; K[np.ix_(q, q)] += 1e10*B.T@B
        for l in T['D']['*ELASTICLINK', '']:                 # local x down the link, y and z level; translations kN/mm, rotations kN.mm/rad
            v = F(l); q = g.d(int(v[1])); s = [float(x) for x in v[11:17]]; S = np.array([s[2]*1e3, s[1]*1e3, s[0]*1e3, s[5]/1e3, s[4]/1e3, s[3]/1e3]); K[q, q] += S; g.sup.append((int(v[1]), q, S)); K[g.d(int(v[2])), g.d(int(v[2]))] += 1.
        g.K = K; g.ev = None
    def d(g, n): i = 6*g.ix[n]; return np.arange(i, i+6)
    def run(g, case):
        """reactions [(bearing node, 6 forces)] and midspan moment and deflection of each girder for a load case of the file (vertical beam loads or self weight), eccentricity included"""
        T = g.T; E = T['el']; f0 = np.zeros(g.M); rows = []
        if case == 'Self Weight':
            for e, (mt, s, i, j) in E.items():
                if mt != 1: continue
                x = T['sec'][s]
                if x['type'] == 'DBUSER': A = x['h']*x['b']
                else: A = np.mean([2*np.trapezoid([w for _, w in outline(k)], [z for z, _ in outline(k)]) for k in x['end']])
                rows.append((e, -A*1e-6*25, 0.))
        else:
            for v in loads(T, case): y = v[5] == 'YES'; rows.append((int(v[0]), float(v[12 if y else 11])*1000, float(v[8])/1000 if y and v[7] == 'LY' else 0.))
        fe = {}
        for e, w, ec in rows:
            l = g.k[e][2]; r = np.zeros(12); r[[2, 8]] = w*l/2; r[4], r[10] = -w*l*l/12, w*l*l/12; r[[3, 9]] = w*ec*l/2; r = g.k[e][3].T@r; fe[e] = r; f0[g.k[e][1]] += r
        U = np.linalg.solve(g.K, f0); g.res = float(np.abs(g.K@U-f0).max()); out = []
        for y in T['Y']:
            e = next(e for e in T['gird'][y] if g.p[E[e][3]][0] == T['S']/2000); k, q, l, Q, zc = g.k[e]; f = k@U[q]-np.linalg.solve(Q.T, fe.get(e, np.zeros(12))); out.append((float(-f[10]), float(U[g.d(E[e][3])[2]])*1000))
        return sum(w*g.k[e][2] for e, w, _ in rows), [(n, -(S*U[q])) for n, q, S in g.sup], out
def report(t):
    bad, info, T = check(t); g = Frame(T); o = ['span %g m, %d girders, girder depth %g mm, %d nodes, %d elements, %d slab strips; cable cover %.0f mm, clear gap %.0f mm' % (T['S']/1000, len(T['Y']), T['H']-T['ts'], len(T['node']), len(T['el']), len(T['strip']), T['cov'], T['gap'])]
    for c in ('Self Weight', 'WET CONC.', 'SIDL CB.1', 'SIDL WC.1'):
        w, R, m = g.run(c); r = sum(v[2] for _, v in R); o.append('%-11s load %9.1f kN  reaction %9.1f kN  moment at midspan %s kNm  deflection %s mm' % (c, w, r, [round(a) for a, _ in m], [round(b, 1) for _, b in m]))
        if abs(w+r) > .002*abs(w) or g.res > 1e-3*abs(w): bad.append('%s: reaction %.1f does not balance the load %.1f' % (c, r, w))
        if max(abs(b) for _, b in m) > T['S']/300: bad.append('%s: deflection %s mm, the model is not stable' % (c, m))
        if max(abs(a[1]-b[1]) for a, b in zip(m, m[::-1])) > .02*max(abs(b) for _, b in m)+.01: bad.append('%s: result not symmetrical %s' % (c, m))
    return bad, info, o, T
if __name__ == '__main__':
    for p in sys.argv[1:]:
        bad, info, o, _ = report(open(p, encoding='cp1252').read()); print('\n'+os.path.basename(p)); print('\n'.join('  '+l for l in o)); print('  blocks that differ from the reference: '+(', '.join(info) or 'none')); print('\n'.join('  ERROR '+b for b in bad) or '  PASS')
