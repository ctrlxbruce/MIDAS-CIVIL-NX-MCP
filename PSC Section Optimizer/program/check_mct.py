"""Reads a written .mct back as text and checks it: references, field counts against the imported reference file, bearing and lane logic, loads, section properties and cable cover.
It cannot replace the import in MIDAS Civil NX."""
import json, math, os, re
from psc_engine import *
from irc_loads import wind
HERE = os.path.dirname(os.path.abspath(__file__))
def parse(t):
    """list of (command, argument, data lines, continuation joined)"""
    o = []; pend = ''
    for l in t.replace('\r', '').split('\n'):
        if l.startswith('*'): h = l.split(';')[0]; k, _, a = h.partition(','); o.append((k.strip(), a.strip(), [])); continue
        if not l.strip() or l.lstrip().startswith(';'): continue
        if l.rstrip().endswith('\\'): pend += l.rstrip()[:-1]+' '; continue
        o[-1][2].append(pend+l); pend = ''
    return o
def ids(t):
    r = []
    for p in t.split():
        if 'to' in p: q = re.split('to|by', p); r += range(int(q[0]), int(q[1])+1, int(q[2]) if len(q) > 2 else 1)
        else: r.append(int(p))
    return r
F = lambda l: [x.strip() for x in l.split(',')]
def shapes(t):
    """for each command: the set of (row kind, number of fields)"""
    o = {}
    for k, a, d in parse(t):
        for i, l in enumerate(d):
            v = F(l); key = re.sub(r'[-+]?\d[\d.eE+-]*', '#', v[0]).split('=')[0].split(' ')[0]
            if k in ('*SECTION', '*DGN-SECT') and len(v) > 1 and v[1] in ('COMPOSITE', 'TAPERED', 'DBUSER'): key = v[1]
            if k in ('*ELASTICLINK',): key = v[3]
            if k in ('*MATERIAL', '*DGN-MATL'): key = v[1]+(v[9] if k == '*MATERIAL' else v[3])
            if k == '*BEAMLOAD': key = v[4]
            if k == '*SPLDCASE' and len(v) == 1: key = 'function'
            o.setdefault(k, set()).add((key, len(v)))
    return o
FREE = {'*LINELANE(ID)', '*MVLDCASE(ID)', '*LOADCOMB', '*STAGE', '*SPAN-INFO', '*PERFORM-ANAL-ENTRY', '*SFUNCTION'}      # rows whose length depends on the bridge
def spline(p, X):
    """natural cubic spline through the points p at the positions X"""
    x, y = np.array(p).T; m = len(x)
    if m == 2: return np.interp(X, x, y)
    h = np.diff(x); A = np.zeros((m, m)); b = np.zeros(m); A[0,0] = A[-1,-1] = 1
    for i in range(1, m-1): A[i,i-1:i+2] = h[i-1], 2*(h[i-1]+h[i]), h[i]; b[i] = 6*((y[i+1]-y[i])/h[i]-(y[i]-y[i-1])/h[i-1])
    c = np.linalg.solve(A, b); i = np.clip(np.searchsorted(x, X)-1, 0, m-2); a, g = (x[i+1]-X)/h[i], (X-x[i])/h[i]; return a*y[i]+g*y[i+1]+((a**3-a)*c[i]+(g**3-g)*c[i+1])*h[i]**2/6
def check(t, M):
    bad = []; P, s, cab, K = M['P'], M['s'], M['cab'], M['K']; B = parse(t); one = {}; err = bad.append; info = []
    for k, a, d in B: one.setdefault(k, []).append((a, d))
    D = lambda k: one[k][0][1] if k in one else (err('%s is missing' % k) or [])
    def need(c, m):
        if not c: err(m)
    # ---- syntax against the reference
    ref = json.load(open(os.path.join(HERE, 'mct_reference.json'))); sh = shapes(t)
    order = [k for k, _, _ in B if k not in ('*USE-STLD', '*CONLOAD', '*BEAMLOAD', '*ELTEMPER', '*BSTEMPER', '*SELFWEIGHT', '*TDN-PRESTRESS')]; ro = [k for k in ref['order'] if k in order]
    need(order == ro, 'block order differs from the reference: %s' % [a for a, b in zip(order, ro) if a != b][:3]); need(len(order) == len(set(order)), 'a block is repeated')
    for k, v in sh.items():
        if k not in ref['shapes']: err('command not in the reference: '+k); continue
        ok = {tuple(x) for x in ref['shapes'][k]}; n = {x[1] for x in ok}
        for q in v:
            if k in FREE: continue
            if q not in ok and not (k in ('*GROUP', '*RIGIDLINK', '*CONSTRAINT', '*PSC-DGN-OPTION', '*PSC-PRINT-OPT', '*PSC-EXPOSURE_CLASS', '*PSC-SHEAR-CONNECTOR', '*TDN-PROFILE', '*TDN-PRESTRESS', '*TENDON-GROUP', '*LOAD-GROUP', '*STLDCASE', '*TDM-LINK', '*DGN-REBAR-PSC', '*REBAR-PSC', '*SECTION', '*DGN-SECT', '*SECTION MANAGER-REBAR', '*SECTION MANAGER-REBAR DESIGN') and q[1] in n): err('%s: row %s has %d fields, reference %s' % (k, q[0], q[1], sorted(ok)[:4]))
    need(not re.search(r'\b(nan|inf|None|np\.)', '\n'.join(l for l in t.split('\n') if not l.lstrip().startswith(';'))), 'nan, inf or None in the file'); need(t.rstrip().endswith('*ENDDATA'), 'no *ENDDATA'); need(all(ord(c) < 128 for c in t), 'non-ASCII character')
    # ---- nodes and elements
    nd = {int(F(l)[0]): tuple(map(float, F(l)[1:4])) for l in D('*NODE')}; el = {int(F(l)[0]): (int(F(l)[2]), int(F(l)[3]), int(F(l)[4]), int(F(l)[5])) for l in D('*ELEMENT')}
    need(len(set(nd.values())) == len(nd), 'two nodes at one point'); pr = [tuple(sorted(e[2:])) for e in el.values()]; need(len(set(pr)) == len(pr), 'two elements between the same nodes')
    mt = {int(F(l)[0]): F(l) for l in D('*MATERIAL')}; sc = {}
    for l in D('*SECTION'):
        v = F(l)
        if len(v) > 2 and v[1] in ('COMPOSITE', 'TAPERED', 'DBUSER'): cur = int(v[0]); sc[cur] = [v]
        else: sc[cur].append([x for x in v if x != ''])
    for i, e in el.items():
        need(e[0] in mt and e[1] in sc and e[2] in nd and e[3] in nd, 'element %d refers to something that is not there' % i); need(e[2] in nd and e[3] in nd and math.dist(nd[e[2]], nd[e[3]]) > 1, 'element %d has no length' % i)
    gir = {g: ids(l.split(',')[3]) for g, l in enumerate(x for x in D('*TDN-PROFILE') if 'SPLINE' in x)}; gl = sorted({e for v in gir.values() for e in v}); need(gl == sorted(e for g in M['gird'] for e in g), 'cables do not cover the girder elements')
    lk = [F(l) for l in D('*ELASTICLINK')]; rg = [F(l) for l in D('*RIGIDLINK')]; fix = ids(D('*CONSTRAINT')[0].split(',')[0]); adj = {}
    for a, b in [e[2:] for e in el.values()]+[(int(v[1]), int(v[2])) for v in lk]+[(int(v[0]), int(v[2])) for v in rg]: adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
    see, st = {fix[0]}, [fix[0]]
    while st:
        for v in adj[st.pop()]-see: see.add(v); st.append(v)
    need(see == set(nd), '%d nodes hang loose' % len(set(nd)-see)); need(len(fix) == 2*M['n'] and all(int(v[2]) in fix for v in lk), 'bearings and supports do not match')
    sy, sz = [float(v[12]) for v in lk], [float(v[13]) for v in lk]; need(sum(x > 1 for x in sy) == 2 and sum(x > 1 for x in sz) == M['n'], 'bearing fixity pattern'); need(all(nd[int(v[1])][:2] == nd[int(v[2])][:2] for v in lk), 'bearing link is not vertical')
    # ---- slab strips: in every bay they must cover the girder length without gap or overlap; diaphragms sit on lines of their own
    go = M.get('go'); bay = {}; dl = set(); dn = 0; Lm = max(v[0] for v in nd.values())
    for e in el.values():
        r = sc[e[1]][0]
        if r[1] != 'DBUSER': continue
        a, b = nd[e[2]], nd[e[3]]
        if r[2] == 'Diaphragm': dl.add(round(a[0], 2)); dn += 1; continue
        w = float(r[15]); bay.setdefault((a[1], b[1]), []).append((a[0]-w/2, a[0]+w/2))
    for k, r in bay.items(): r.sort(); need(abs(r[0][0]) < .2 and abs(r[-1][1]-Lm) < .2 and all(abs(q[0]-p[1]) < .2 for p, q in zip(r, r[1:])), 'slab strips between y %g and %g leave a gap or overlap' % k)
    if go:
        need(not bay and not any(x[0][2].startswith('Slab') for x in sc.values()), 'slab strips in a girder-only file'); need(len(dl) == 3 and dn == 3*(M['n']-1), 'diaphragms'); need({round(p[1], 1) for p in nd.values()} == {round(y*1000, 1) for y in M['Y']}, 'a node off the girder lines')
        need({nd[e[2]][0] for e in el.values() if sc[e[1]][0][1] == 'DBUSER'} >= {nd[int(v[0])][0] for v in rg}, 'no end diaphragm at the bearings: nothing holds the girder against torsion')
    yy = sorted({v for k in bay for v in k}); go or need(len({len(r) for r in bay.values()}) == 1 and sorted(bay) == list(zip(yy, yy[1:])) and abs(yy[-1]-yy[0]-P['B']*1000) < .5, 'slab strips across the deck'); need(len(dl) == 3 and not dl & {round((a+b)/2, 2) for r in bay.values() for a, b in r}, 'diaphragm lines')
    # ---- groups, stages, cases
    names = {k: [F(l)[0] for l in D(k)] for k in ('*GROUP', '*BNDR-GROUP', '*LOAD-GROUP', '*TENDON-GROUP', '*STLDCASE')}
    for l in D('*GROUP'): v = F(l); need(set(ids(v[1])) <= set(nd) and set(ids(v[2])) <= set(el), 'group %s' % v[0])
    ge = sorted(e for l in D('*GROUP') for e in ids(F(l)[2])); need(ge == sorted(el), 'groups do not hold every element once')
    act = []; gone = []; stg = []; alo = []
    for l in D('*STAGE'):
        k, _, v = l.strip().partition('='); v = F(v)
        if k == 'NAME': stg.append(v[0]); need(float(v[1]) > 0, 'stage %s has no duration' % v[0]); dur = float(v[1]); steps = []
        elif k == 'STEP': steps = [float(x) for x in v]; need(all(0 < x < dur for x in steps) and steps == sorted(set(steps)), 'stage steps')
        elif k == 'AELEM': act += v[::2]
        elif k == 'ABNDR': gone += v[::2]
        elif k == 'ALOAD': alo += v[::2]; need(all(x == 'FIRST' or float(x) in steps for x in v[1::2]), 'load day is not a step of stage %s' % stg[-1])
    need(sorted(act) == sorted(names['*GROUP']), 'every group must start once in the stages'); need(sorted(gone) == sorted(names['*BNDR-GROUP']), 'boundary groups in the stages'); need(len(alo) == len(set(alo)) and set(alo) <= set(names['*LOAD-GROUP']), 'load groups in the stages')
    PERM = ('Self Weight','WET CONC.','SIDL WC.1','SIDL CB.1','PREST.-LOAD.2'); grp = {}; rows_ = {}
    ld = [(k, a, d) for k, a, d in B]; ne = {}; cur = None; seen = []; sums = {}; used = set()
    for k, a, d in ld:
        if k == '*USE-STLD': cur = a; need(a in names['*STLDCASE'] and a not in seen, 'load case %s' % a); seen.append(a); continue
        if cur and k in ('*CONLOAD', '*BEAMLOAD', '*ELTEMPER', '*BSTEMPER', '*SELFWEIGHT', '*TDN-PRESTRESS'):
            for l in d:
                v = F(l); w0 = [x for x in v if x in names['*LOAD-GROUP']]; grp.setdefault(cur, set()).update(w0); rows_.setdefault(cur, []).append([x for x in v if x not in w0])
                if k == '*BEAMLOAD':
                    need(int(v[0]) in el, 'load on element %s' % v[0]); g = next((x for x in v[10:] if x in names['*LOAD-GROUP']), None); need(g, 'load group of %s' % cur); used.add(g); e = el[int(v[0])]; ln = math.dist(nd[e[2]], nd[e[3]])
                    # every beam load from the offset point (deck top on the girder axis, type 1), never from the centroid (type 0): wind at its height, uplift a quarter of the width off the centre, all others at the deck top itself
                    zs_ = P['twc']+1-(s['D']+P['ts']+P['twc']+1)/2; w_ = {'Longitudnal Wind Load (Str.)': zs_, 'Transverse Wind Load (Str.)': zs_, 'Long. Wind with LL (Str.)': zs_, 'Trans. Wind with LL (Str.)': zs_, 'Longitudnal Wind Load (LL)': P['twc']+1.5, 'Transverse Wind Load (LL)': P['twc']+1.5, 'Uplift Wind Load (Str.)': -P['B']/4, 'Uplift Wind with LL (Str.)': -P['B']/4}.get(cur, 0)
                    need(v[5] == 'YES' and v[6] == '1' and v[7] == ('LY' if v[3] == 'GZ' else 'GZ') and all(abs(float(x)-w_*1000) < .1 for x in v[8:10]), 'eccentricity of %s on element %s: must be measured from the offset point' % (cur, v[0])); need(not cur.endswith('SIDL CB.1'), 'crash barrier as a beam load')
                    i = 11; x1, q1, x2, q2 = map(float, v[i:i+4]); need(0 <= x1 < x2 <= 1 and q1 == q2, 'load position in %s' % cur); sums.setdefault((cur, v[3]), 0); sums[cur, v[3]] += q1*(x2-x1)*ln
                elif k == '*CONLOAD':
                    need(cur.endswith('SIDL CB.1') and int(v[0]) in nd and v[7] in names['*LOAD-GROUP'], 'nodal load in '+cur); used.add(v[7]); p = nd[int(v[0])]; q = list(map(float, v[1:7])); need(q[0] == q[1] == q[4] == q[5] == 0 and q[2] < 0, 'nodal load of the crash barrier'); ne.setdefault(cur, []).append((p[0], p[1], q[2], q[3]))
                elif k == '*TDN-PRESTRESS': used.add(v[6]); need(v[6] in names['*LOAD-GROUP'], 'prestress group')
                elif k == '*ELTEMPER': used.add(v[2])
                elif k == '*SELFWEIGHT': used.add(v[3])
                elif 'ELEMENT' not in l: used.add(v[4])
    need(seen == names['*STLDCASE'], 'load cases without loads: %s' % (set(names['*STLDCASE'])-set(seen))); need(used == set(names['*LOAD-GROUP']), 'load groups not used: %s' % (set(names['*LOAD-GROUP'])^used))
    stage_g = {'DL','wet conc.','SIDL CB','SIDL WC'}|{x for x in names['*LOAD-GROUP'] if x.startswith('PS-')}; 
    for c in PERM: need(rows_.get(c), 'no loads in '+c); need(grp.get(c, {0}) <= set(alo), 'load group of %s is in no stage' % c)
    need(names['*STLDCASE'][-5:] == list(PERM), 'the permanent cases must be last in the list'); need([F(l)[2] for l in D('*STAGE-CTRL') if l.strip().startswith(('DL,', 'Erection'))] == ['Self Weight','WET CONC.','SIDL WC.1'], 'stage control: DL, Erection Load 2 and 3')
    # stages as in the reference model: cables one after the other before the slab, wet concrete, composite section 14 days later, barrier and wearing coat 14 days after that
    sg_ = {}
    for l in D('*STAGE'):
        k, _, v = l.strip().partition('=')
        if k == 'NAME': cur = F(v)[0]; sg_[cur] = {'t': float(F(v)[1])}
        else: sg_[cur][k] = F(v)
    n1_, n2_ = cab['n1'], cab['n2']; s1 = sg_['CS-1']; ps_ = ['PS-%d' % (i+1) for i in range(n1_+n2_)]; need(s1['AELEM'] == ['GIRDERS', '%g' % P['t1']] and s1['ALOAD'][:2] == ['DL', 'FIRST'] and s1['ALOAD'][2::2] == ps_[:n1_] and s1['ALOAD'][3::2] == s1['STEP'], 'stage CS-1: every cable needs its own step on the girder of %g days' % P['t1'])
    need(sg_['CS-2']['ALOAD'] == ['wet conc.', 'FIRST'] and 'AELEM' not in sg_['CS-2'] and 'AELEM' in sg_['CS-3'] and sg_['CS-4']['ALOAD'] == ['SIDL CB', 'FIRST', 'SIDL WC', 'FIRST'] and sg_['CS-4']['t'] == 10000, 'stages CS-2 to CS-4'); need(('CS-3A' in sg_) == (n2_ > 0) and (P.get('stg', 1) == 2 or n2_ == 0), 'cables stressed after the slab')
    need(set(alo) == stage_g, 'permanent loads or cables missing in the stages: %s' % (stage_g ^ set(alo)))
    # crash barrier: nodal loads on one line of nodes per side; total, centre along the bridge and moment about the bridge axis must be those of the barrier
    for c in ('SIDL CB.1',):
        for sg in (-1, 1):
            r = [x for x in ne.get(c, []) if x[1]*sg > 0]; w_ = P['gc']*.295625*M['Lg']; f_ = -sum(x[2] for x in r); need(len({x[1] for x in r}) == 1 and abs(f_-w_) < .001*w_, 'crash barrier %s: %.2f kN on the nodes, expected %.2f' % (c, f_, w_)); need(abs(sum(x[0]*x[2] for x in r)/-f_/1000+M['Lg']/2-M['Lg']) < .002 if r else False, 'crash barrier not even along the bridge')
            need(abs(sum(x[2]*x[1]+x[3] for x in r)/-(w_*1000)-sg*(P['B']/2-.16889)) < .002, 'crash barrier is not at its centre of mass')
            need(go or len(r) == len({round((a+b)/2, 2) for a, b in next(iter(bay.values()))}), 'crash barrier: a node line of the deck strips has no load')
    # ---- load totals against the engine
    Lg, n = M['Lg'], M['n']; tot = M['tot']; W = P['B']; dia = 2*(n-1)*P['tdia']*(s['D']-.2)*(M['S']-min(s['bb'], s['bt']))*P['gc']+(n-1)*M['q']['Pd']
    # wind worked out again from the inputs (kN on the whole deck), IRC:6 cl. 209 of Amendment 10: 0.6 V2 x area x drag factor
    ip = lambda x, a, b: float(np.interp(x, a, b)); hz = [10, 15, 20, 30, 50]; k2 = {1: [1.05, 1.09, 1.12, 1.15, 1.2], 2: [1, 1.05, 1.07, 1.12, 1.17], 3: [.91, .97, 1.01, 1.06, 1.12], 4: [.8, .8, .8, .97, 1.1]}[int(P['terr'])]; V = lambda v, z: v*ip(v, [33, 39, 44, 47, 50, 55], [1.05, 1.06, 1.07, 1.07, 1.08, 1.08])*ip(z, hz, k2)*(1.2 if P['hill'] else 1)
    a_ = s['D']+P['ts']+P['twc']+1; cd = lambda d: ip(W/d, [1, 2, 6], [2.2, 1.5, 1.3]); v1 = V(P['VbL'], P['Hd']); c1 = min(1, 36/v1)**2; q0, q1_, q2 = .6e-3*V(P['Vb'], P['Hd'])**2, .6e-3*v1**2*c1, .6e-3*V(P['VbL'], P['Hd']+3)**2*c1
    if M['L'] > 40 or P['Hd'] > 20: w_ = wind(P, M['H'], W, M['L']); q0, q1_, q2, al = w_['Pz'], w_['Pz1'], w_['wTL']/2.4, .38          # long spans: hourly mean x gust factor may govern; taken from the load module
    else: al = .25
    T0, T1_, TL = q0*a_*cd(a_)*Lg, q1_*a_*cd(max(a_, 3))*Lg, q2*2.4*Lg
    T0 = max(T0, T1_); WN = (('Transverse Wind Load (Str.)','GY',T0), ('Longitudnal Wind Load (Str.)','GX',al*T0), ('Uplift Wind Load (Str.)','GZ',max(q0, q1_)*.9*W*Lg), ('Transverse Wind Load (LL)','GY',TL), ('Longitudnal Wind Load (LL)','GX',al*TL)); M['wind'] = {c: v for c, _, v in WN}
    # temperature: rise and fall, and the strips of the gradient joined without a jump
    tr_ = {a: {float(F(l)[1]) for l in d} for (a, k, d) in ((x[0], x[1], x[2]) for x in zip([a for k, a, _ in B if k == '*USE-STLD'], ['*ELTEMPER']*2, [d for k, a, d in B if k == '*ELTEMPER']))}
    need(sorted(len(v) for v in tr_.values()) == [1, 1] and abs(min(tr_['Temp. Rise'])-P['Tup']) < .001 and abs(min(tr_['Temp. Fall'])+P['Tdn']) < .001, 'uniform temperature')
    for c_, sg in (('+ve TPG', 1), ('-ve TPG', -1)):
        r = [[float(v[i]) for i in (7, 9, 10, 11)] for v in (F(l) for a, k, d in [(a, k, d) for (k0, a, _), (k, _, d) in zip(B, B[1:]) if k0 == '*USE-STLD' and a == c_] for l in d if 'ELEMENT' in l)]; r = r[:next((i for i, x in enumerate(r) if i and x[0] == 0), len(r))]
        need(r[0][0] == 0 and abs(r[-1][1]-M['H']*1000) < .2 and all(abs(p[1]-q[0]) < .2 and p[3] == q[2] for p, q in zip(r, r[1:])) and all(sg*x >= 0 for q in r for x in q[2:]) and sg*r[0][2] == (17.8 if sg > 0 else 10.6) and all(abs(float(gradT(M['H'], x[i]/1000, sg < 0))-x[i+2]) < .01 for x in r for i in (0, 1)), 'temperature gradient '+c_)
    for c, d, v in WN+(('WET CONC.','GZ',-(P['ts']*W*P['gc']*Lg+dia)), ('SIDL WC.1','GZ',-P['twc']*P['gwc']*(W-2*P['kb'])*Lg), ('Braking','GX',K['br'])):
        got = sums.get((c, d), 0); need(abs(got-v) <= .0005*abs(v)+.01, '%s total %.2f kN, expected %.2f' % (c, got, v))
    q1 = 0.0
    for g in M['gird']:
        for e in g: a_ = [props(shape(s, 2*float(r[0])/1000))[0] for r in (sc[el[e][1]][3][:1], sc[el[e][1]][-1 if sc[el[e][1]][0][1] == 'TAPERED' else 3][:1])] if sc[el[e][1]][0][1] == 'COMPOSITE' else [props(shape(s, 2*float(r[0])/1000))[0] for r in (sc[el[e][1]][4], sc[el[e][1]][8])]; q1 += sum(a_)/2*math.dist(nd[el[e][2]], nd[el[e][3]])/1000*P['gc']
    need(F(D('*PSC-DGN-PARAM')[0])[0] == '32', 'the PSC design code is not IRC:112-2020 (32)')
    g_ = mt[1]; need((abs(float(g_[13])*1e9-P['gc']) < .01) if g_[9] == '2' else P['gc'] == 25, 'weight of the girder concrete is not %g kN/m3' % P['gc']); need(all(float(mt[i][13]) == 0 for i in mt if mt[i][2].endswith('_NOWT')), 'slab strips have weight')
    need(abs(q1-tot['sw']) < .006*tot['sw'], 'girder weight %.1f, expected %.1f' % (q1, tot['sw']))
    # ---- sections rebuilt from the written numbers
    for i, x in sc.items():
        if x[0][1] == 'DBUSER': continue
        o = 2 if x[0][1] == 'COMPOSITE' else 3; hs = [r for r in x[o::2] if len(r) == 10]; need(all(abs(sum(map(float, r[1:]))-s['D']*1000) < .1 for r in hs) and hs, 'section %d: heights do not add to the depth' % i)
        r1, r2 = [float(v) for v in x[o]][1:], [float(v) for v in x[o+1]]; w, tf_, bf = r2[0]*2, r2[1]*2, r2[4]*2
        A, yb, I = props([(bf/1e3, bf/1e3, r1[8]/1e3), (bf/1e3, w/1e3, r1[5]/1e3), (w/1e3, w/1e3, r1[4]/1e3), (w/1e3, tf_/1e3, r1[1]/1e3), (tf_/1e3, tf_/1e3, r1[0]/1e3)]); E0 = props(shape(s) if abs(w/1000-s['bw']) < 1e-6 else shape(s, w/1000))
        need(max(abs(A/E0[0]-1), abs(yb/E0[1]-1), abs(I/E0[2]-1)) < 1e-4, 'section %d: area, centroid or inertia differ from the design' % i); need(w < min(tf_, bf), 'section %d: web as wide as a flange' % i)
    # ---- cables: count, force, cover, gap on a fine grid with the spline that MIDAS draws through the points
    pf = D('*TDN-PROFILE'); T = []; 
    for l in pf:
        if 'SPLINE' in l: T.append(([], []))
        elif l.strip()[:2] in ('Y=', 'Z='): v = F(l.strip()[2:]); T[-1]['YZ'.index(l.strip()[0])].append((float(v[0]), float(v[1])))
    need(len(T) == n*(cab['n1']+cab['n2']), 'number of cables'); u = M['U']; f_, cv = u['phi'], P['cov']; xs = np.linspace(0, Lg, 241); H = M['H']; cur = []
    C = [(spline(y, xs*1000)/1000, H+spline(z, xs*1000)/1000) for y, z in T[:cab['n1']+cab['n2']]]; cov = gap = gm = 9.; worst = 0; at = None
    for i, x in enumerate(xs):
        a = min(x, Lg-x); tt = min(max((a-P['Ls'])/P['Lt'], 0), 1); bw = bwe(s)+(s['bw']-bwe(s))*tt; uu = abs(x-Lg/2)/(Lg/2)
        for c, (y, z) in enumerate(C):
            mid_, end_ = M['q']['mid'][c], M['q']['end'][c]; worst = max(worst, abs(z[i]-(mid_+(end_-mid_)*uu*uu)))
            k_ = (cov, x); cov = min(cov, z[i]-f_/2, width(s, max(z[i]-f_/2, 0), bw)/2-abs(y[i])-f_/2, width(s, z[i]+f_/2, bw)/2-abs(y[i])-f_/2, s['D']-z[i]-f_/2); at = (float(x), c+1, float(y[i]), float(z[i])) if cov < k_[0] else at
            for y2, z2 in C[:c]: gg = math.hypot(y[i]-y2[i], z[i]-z2[i])-f_; gap = min(gap, gg); gm = min(gm, gg) if uu <= .5 else gm
    need(cov > cv-.0005, 'cover to sheath %.0f mm' % (cov*1000)); need(gap > min(f_, .05)-.0005 and gm > f_-.0005, 'clear gap between sheaths %.0f mm' % (gap*1000)); need(worst < .004, 'cable is %.1f mm off the design parabola' % (worst*1000))
    fo = [float(F(l)[3]) for k, a, d in B if k == '*TDN-PRESTRESS' for l in d]; need(len(fo) == len(T) and all(abs(v-P['jack']*P['fpk']*cab['ns']*P['a1']/1000) < .1 for v in fo), 'jacking force'); need({F(l)[0] for k, a, d in B if k == '*TDN-PRESTRESS' for l in d} == {l.strip()[5:].split(',')[0] for l in pf if 'NAME=' in l}, 'cable names')
    pt_ = F(D('*TDN-PROPERTY')[0]); need(abs(float(pt_[3])-cab['ns']*P['a1']) < .1, 'cable area')
    # ---- bars inside the concrete, steel against the need
    rb = {}; 
    for l in D('*REBAR-PSC'):
        v = F(l)
        if v[0].startswith('SECT='): cur = int(v[0][5:]); rb[cur] = [None, []]
        elif v[0] in 'IJ': rb[cur][1].append((v[0], float(v[4]), float(v[6])))
        else: rb[cur][0] = v
    need(set(rb) == {i for i, x in sc.items() if x[0][1] != 'DBUSER'} == {int(F(l)[0]) for l in D('*COMP-GEN-SECT-PSC-DESIGN')}, 'reinforced sections'); Bc = round(M['Bc']*1000, 1)
    for i, (h, b) in rb.items():
        need(float(h[3]) >= M['need'][i]-1 or float(h[3])*1000/float(h[1]) >= M['need'][i]-1.5, 'stirrups of section %d' % i); x = sc[i]; o = 3 if x[0][1] == 'COMPOSITE' else 4; wj = {'I': float(x[o][0]), 'J': float(x[o if o == 3 else 8][0])}
        for e, y, z in b: zz = H-z/1000; need(0 < zz < s['D'] and abs(y-Bc/2)/1000 <= width(s, zz, 2*wj[e]/1000)/2-.04, 'a bar of section %d is outside the concrete' % i)
    cn = {}
    for l in D('*PSC-SHEAR-CONNECTOR'):
        v = F(l)
        for e in ids(v[0]): cn[e] = float(v[6])
    need(sorted(cn) == gl and all(cn[e] >= M['nj'][el[e][1]]-2 for e in gl), 'joint steel'); need(sorted(int(x) for l in D('*SPAN-INFO') if re.match(r'\s*\d', l) for x in F(l)[::3]) == gl, 'span information')
    # ---- moving load
    lane = {}; imp = {}
    for l in D('*LINELANE(ID)'):
        v = F(l)
        if v[0].startswith('NAME='): cur = v[0][5:]; lane[cur] = []; need(v[1:5] == ['LANE', '', '0', '0'] if go else v[1] == 'CROSS' and v[2] in names['*GROUP'], 'lane group')
        else: v = [x for x in v if x]; lane[cur] += [(int(v[i]), float(v[i+1]), float(v[i+3])) for i in range(0, len(v), 6)]
    cw = P['B']/2-P['kb']; mc = {}; mv = {}; veh = {l.strip()[5:].split(',')[0] for l in D('*VEHICLE') if 'NAME=' in l}; hw = {'Class A': (2.3, .15), 'Class 70R': (2.79, 1.2), 'Special Vehicle': (3.0, 0)}
    lg = {}
    for a, v in lane.items():
        if go: lg[a] = next((g for g, e in enumerate(M['gird']) if e == [x[0] for x in v]), None); need(lg[a] is not None and {x[1] for x in v} == {0.0} and len({x[2] for x in v}) == 1, 'lane '+a); continue
        need([x[0] for x in v] == M['gird'][M['n']//2] and len({x[1:] for x in v}) == 1, 'lane '+a)
    for l in D('*MVLDCASE(ID)'):
        v = F(l)
        if v[0].startswith('NAME='): cur = v[0][5:]; mc[cur] = int(v[-1])
        else:
            need(v[3] in veh and all(x in lane for x in v[4:]) and int(v[2]) == len(v[4:]), 'moving case '+cur)
            if go: mv[cur] = (v[3], lg.get(v[4])); need(len(v) == 5 and v[0] == '1', 'moving case '+cur); continue
            ys = sorted(M['Y'][M['n']//2]-lane[x][0][1]/1000 for x in v[4:]); w, c = hw[v[3]]
            need(max(abs(ys[0]), abs(ys[-1]))+w/2+c <= cw+.002, 'vehicle too close to the kerb in '+cur); need(all(b-a-w >= (min(1.2, max(.4, 2*cw-4.9)) if v[3] == 'Class A' else 1.2)-.002 for a, b in zip(ys, ys[1:])), 'vehicles too close together in '+cur)
    im_ = 4.5/(6+M['L']); need(all(abs(x[2]-(.0001 if a.startswith('SV') else im_)) < 6e-5 for a, v in lane.items() for x in v), 'impact factor must be the added part %.4f' % im_)      # MIDAS adds it to 1
    need(set(lane) == {x for l in D('*MVLDCASE(ID)') if 'NAME=' not in l for x in F(l)[4:]}, 'a lane is not used'); need(F(D('*PERFORM-ANAL-ENTRY')[0])[2:] == [str(i+1) for i in range(len(mc))] and list(mc.values()) == list(range(1, len(mc)+1)), 'moving cases and the analysis list')
    # ---- spectrum, modes, combinations
    need(F(D('*ANAL-CTRL')[0])[7] == 'YES', 'local axis of tapered sections (*ANAL-CTRL, field 8) must be YES'); need(int(F(D('*EIGEN-CTRL')[0])[1]) == 150, 'number of modes')
    fn = {F(l.strip()[5:])[0] for l in D('*SFUNCTION') if 'FUNC=' in l}; nm = int(F(D('*EIGEN-CTRL')[0])[1]); rs = [F(l)[0][5:] for l in D('*SPLDCASE') if 'NAME=' in l]; rows = D('*SPLDCASE'); need(all(rows[4*i+2].strip() in fn and rows[4*i+3].count('YES') == nm for i in range(len(rs))), 'spectrum function or number of modes')
    # permanent loads: type as in the reference (self weight D, the others CS); the combinations take them from the stages
    lt = {F(l)[0]: F(l)[1] for l in D('*STLDCASE')}; ONE = ('Self Weight','WET CONC.','SIDL WC.1','SIDL CB.1','PREST.-LOAD.2'); need([lt.get(c) for c in ONE] == ['D','CS','CS','CS','CS'] and sum(v == 'CS' for v in lt.values()) == 4, 'type of the permanent load cases'); cb = {}; fac = {}
    CSR = ('DL','Erection Load 2','Dead Load','Erection Load 3'); SEC_ = ('Tendon Secondary','Creep Secondary','Shrinkage Secondary')
    need(all(r[-1][7] == '0' if r[0][1] == 'COMPOSITE' else r[1][6] == '0' for r in sc.values() if r[0][1] != 'DBUSER'), 'slab weight counted twice: Dgd/Dsb must be 0')
    for l in D('*LOADCOMB'):
        v = F(l)
        if v[0].startswith('NAME='): cur = v[0][5:]; need(cur not in cb and len(cur) <= 20, 'combination name '+cur); cb[cur] = []; ty = v[4]
        else:
            for a, b, c in zip(v[::3], v[1::3], v[2::3]):
                src = {'ST': {c for c, t in lt.items() if t not in ('CS', 'D')}, 'CS': CSR+('Tendon Primary',)+SEC_, 'MV': mc, 'RS': rs, 'CBC': [x for x in cb if x != cur]}.get(a, []); need(b in src, 'combination %s uses %s %s, which is not defined before it' % (cur, a, b)); need((a, b) not in cb[cur], 'combination %s repeats %s' % (cur, b)); cb[cur].append((a, b)); fac[cur, b] = float(c)
    if go:                         # each arrangement: the shares must give back the number of vehicles and their position across the deck, and the vehicles must fit between the kerbs
        VN = {'A': 'Class A', 'R': 'Class 70R', 'SV': 'Special Vehicle'}; at_ = [a for c in ('LL-NORM', 'LL-SV') for _, a in cb.get(c, [])]; need(sorted(at_) == sorted(a[0] for a in M['arr']), 'live load arrangements'); need(all((c in at_) == any(a == 'MV' for a, _ in r) for c, r in cb.items()), 'a girder live load case is used outside the arrangements'); need(all(fac[c, a] == 1 for c in ('LL-NORM', 'LL-SV') for _, a in cb.get(c, [])), 'factor of an arrangement')
        for nm_, red, vs, _ in M['arr']:
            need(abs(red-(1 if vs[0][0] == 'SV' else lane_red(sum(2 if t == 'R' else 1 for t, _ in vs)))) < 1e-9, 'lane reduction in '+nm_)
            for t in {t for t, _ in vs}:
                y_ = [y for u, y in vs if u == t]; r = [(M['Y'][mv[b][1]], fac[nm_, b]) for a, b in cb[nm_] if mv[b][0] == VN[t]]; need(abs(sum(f for _, f in r)-red*len(y_)) < 1e-4 and abs(sum(y*f for y, f in r)-red*sum(y_)) < 1e-3, 'live load lost, doubled or moved in '+nm_)
            v = sorted((y, hw[VN[t]]) for t, y in vs); need(all(abs(y)+w/2+c <= cw+.002 for y, (w, c) in v), 'vehicle too close to the kerb in '+nm_); need(all(b[0]-a[0]-(a[1][0]+b[1][0])/2 >= (min(1.2, max(.4, 2*cw-4.9)) if a[1][0] == b[1][0] == 2.3 else 1.2)-.002 for a, b in zip(v, v[1:])), 'vehicles too close together in '+nm_)
    for c, r in cb.items():
        w = [b for a, b in r if a == 'CS']
        if re.match(r'(U|R|F)\d|QP', c):
            u_ = c[0] == 'U'; mn = c == 'U8-EQ-MIN'; need(w == list(CSR)+([] if u_ else ['Tendon Primary'])+list(SEC_), 'permanent loads or prestress in '+c); need([fac[c, x] for x in CSR] == ([1]*4 if mn else [1.35, 1.35, 1.35, 1.75] if u_ else [1, 1, 1, 1.2]), 'factors of the permanent loads in '+c)
            need(all(fac[c, x] == (1 if u_ else 1.1 if c.endswith('PMAX') else .9) for x in w if x.startswith('Tendon')) and all(fac[c, x] == 1 for x in SEC_[1:]), 'prestress factor in '+c)
        else: need(not w, 'permanent load in '+c)
    # the combinations are those of the reference: same names in the same order, same members and factors; only the live load members follow the lanes
    tp, k_ = {}, None
    for l in open(os.path.join(HERE, 'mct_template.txt'), encoding='cp1252').read().split('*LOADCOMB')[1].split('\n*')[0].split('\n')[1:]:
        v = F(l)
        if l.strip().startswith(';') or not l.strip(): continue
        if v[0].startswith('NAME='): k_ = v[0][5:]; tp[k_] = []
        else: tp[k_] += [(a, b, float(c)) for a, b, c in zip(v[::3], v[1::3], v[2::3])]
    sv_ = any(x.startswith(('LL-SV', 'SV ')) or 'SV' in x for x in mc); tp = {k: [x for x in v if sv_ or '-SV' not in x[1]] for k, v in tp.items() if sv_ or '-SV' not in k}; mine = {k: [(a, b, fac[k, b]) for a, b in v] for k, v in cb.items() if not re.match('LL-(MIX|ARR)', k)}
    need(list(mine) == list(tp) and all(mine[k] == v for k, v in tp.items() if k not in ('LL-NORM', 'LL-SV')), 'combinations differ from the reference model: %s' % [k for k in set(tp)|set(mine) if tp.get(k) != mine.get(k) and k not in ('LL-NORM', 'LL-SV')][:4])
    need(all((r[0][3:10] == ['CT', '0', '1', '0', '0', '1', '%g' % (-P['ts']*1000)]) == (r[0][2] == 'Diaphragm') for r in sc.values() if r[0][1] == 'DBUSER'), 'diaphragms must hang under the slab')
    sg = {tuple(fac.get((c, r), 0) for r in ('EQ-L', 'EQ-T', 'EQ-V')) for _, c in cb['EQ']}; need(len(sg) == 24 and all(sorted(map(abs, x)) == [.3, .3, 1] for x in sg) and fac['U7-EQ', 'EQ'] == fac['U8-EQ-MIN', 'EQ'] == 1.5, 'seismic directions')
    need(M['hog'][0] >= M['hog'][1], 'top bars: hogging by the vertical earthquake alone %.0f kNm, resistance %.0f' % M['hog'][::-1])
    # ---- torsion steel and sideways bending of the girder by the cables of each stage (bare girder, stresses of the engine + Mz)
    for l1, l2 in zip(D('*REBAR-PSC'), D('*REBAR-PSC')[1:]):
        if l1.strip().startswith('SECT='):
            i = int(F(l1)[0][5:]); v = F(l2); j = v.index('YES', 5); at1 = float(v[j+2])*1000/float(v[j+1]); T_ = M['tor'][i]; need(float(v[3])*1000/float(v[1]) >= M['need'][i]-1.5 and at1 >= T_[1]-1 and float(v[j+3]) >= T_[2]-1, 'torsion steel of section %d' % i)
    pr_ = lambda b: sum(h*(p**3+p*p*q+p*q*q+q**3)/48 for p, q, h in shape(s, b)); st_ = M['q']['st']; xs_ = [q_['x']+P['proj'] for q_ in st_]; iv = lambda k, x: float(np.interp(min(x, M['Lg']-x), xs_, [q_[k] for q_ in st_])); low = 9
    for x in np.linspace(P['Ls'], M['Lg']-P['Ls'], 161):
        a_ = min(x, M['Lg']-x); bw_ = bwe(s)+(s['bw']-bwe(s))*min(max((a_-P['Ls'])/P['Lt'], 0), 1); mz = iv('P1i', x)/cab['n1']*abs(sum(spline([(p[0], p[1]) for p in pt], [x])[0] for pt in M['pts'][:cab['n1']])); lo_ = min(iv('t_t', x)-mz*s['bt']/2/pr_(bw_)/1000, iv('t_b', x)-mz*s['bb']/2/pr_(bw_)/1000); M['tx'] = float(x) if lo_ < low else M.get('tx'); low = min(low, lo_)
    need(low >= -fctm(M['q']['fck1']), 'transfer: tension %.2f MPa at a flange tip, cables pull the girder sideways' % low); M['tip'] = low
    flat = lambda c: {y for a, b in cb[c] for y in ([(a, b)]+list(flat(b)) if a == 'CBC' else [(a, b)])}; top = set().union(*[flat(c) for c in ('ULS-ENV','SLS-RARE','SLS-FREQ','SLS-QP')]); need({('MV', m) for m in mc} <= top and {('RS', r) for r in rs} <= top, 'a live load or seismic case is in no design combination'); need({('ST', x) for x in names['*STLDCASE'] if lt[x] not in ('CS', 'D') and x != 'LL Seis Mass'} <= top, 'a static case is in no design combination'); need(all(v for v in cb.values()), 'empty combination')
    cp = [int(l.strip()[4:].split(',')[0]) for l in D('*CPOSECT4CS') if 'SEC=' in l]; need(sorted(cp) == sorted(rb), 'stage composite sections'); need(D('*REBAR-PSC') == D('*DGN-REBAR-PSC') and D('*SECTION') == D('*DGN-SECT') and D('*SECTION MANAGER-REBAR') == D('*SECTION MANAGER-REBAR DESIGN'), 'design copies differ')
    info.append('%d nodes, %d elements, %d cables, %d lanes, %d moving cases, %d combinations' % (len(nd), len(el), len(T), len(lane), len(mc), len(cb))); M['at'] = at; info.append('Cover to sheath %.0f mm, clear gap %.0f mm, cable within %.1f mm of the design parabola' % (cov*1000, gap*1000, worst*1000))
    info.append('Wind on the whole deck, kN: '+', '.join('%s %.1f' % x for x in M['wind'].items()))
    info.append('Total reactions to compare in MIDAS, kN: Self Weight %.0f, WET CONC. %.0f, SIDL CB.1 %.0f, SIDL WC.1 %.0f. In the stage results (CS): DL %.0f, Erection Load 2 (wet slab) %.0f, Erection Load 3 (wearing coat) %.0f, Dead Load (barrier) %.0f' % (tot['sw'], tot['wet'], tot['cb'], tot['wc'], tot['sw'], tot['wet'], tot['wc'], tot['cb'])); return bad, info
