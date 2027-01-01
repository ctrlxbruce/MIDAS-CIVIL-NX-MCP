"""Independent 3D beam solver for a written deck model (numpy only, linear static). It is a check of load sharing and equilibrium, not a replacement for MIDAS.
Units kN, m. Beams are at their centroid below the node (offset centre-top), bearings are the elastic links of the model."""
from psc_engine import *
class Frame:
    def __init__(g, M, slab=True):
        P, s = M['P'], M['s']; g.M = M; g.nd = {i: np.array(p)/1000 for i, p in M['nodes'].items()}; ids = list(g.nd); g.ix = {v: i for i, v in enumerate(ids)}; N = 6*len(ids); K = np.zeros((N, N)); g.N = N; g.k = {}
        Eg, Es = Ecm(s['fck'])*1000, Ecm(P['fcks'])*1000; m = Es/Eg; ts, D = P['ts'], s['D']; Bc = M['Bc']
        def gir(bw):
            p = shape(s, bw); A, yc, I = comp(props(p), Bc, ts, m, D); J = sum(b*t**3/3 for b, t in ((s['bt'], s['tf']+HTF/2), (D-s['tf']-s['tb'], bw), (s['bb'], s['tb']+s['hb']/2)))+Bc*ts**3/3*m
            Iz = m*ts*Bc**3/12+(s['tf']*s['bt']**3+s['tb']*s['bb']**3+(D-s['tf']-s['tb'])*bw**3)/12; return A, I, Iz, J, D+ts-yc, Eg
        def rect(h, b, E): a, c = max(h, b), min(h, b); return h*b, b*h**3/12, h*b**3/12, a*c**3*(1/3-.21*c/a*(1-c**4/12/a**4)), h/2, E
        a, b = gir(s['bw']), gir(bwe(s)); SC = {1: a, 2: a, 3: a, 4: b, 10: rect(D-DIA, P['tdia'], Es)}; SC[10] = (*SC[10][:4], ts+SC[10][4], Es)          # diaphragm hangs under the slab
        t_ = lambda h: (h-s['bw']*500)/(bwe(s)*500-1-s['bw']*500); SC.update({i: tuple(u+(v-u)*(t_(h)+t_(k))/2 for u, v in zip(a, b)) for i, (h, k) in M['HS'].items() if i > 4}); SC.update({i: rect(ts, w/1000, Es) for w, i in M['ss'].items()})
        for e, (_, sec, i, j) in M['el'].items():
            A, Iy, Iz, J, zc, E = SC[sec]; d = g.nd[j]-g.nd[i]; l = math.sqrt(d@d); G = E/2.4; k = np.zeros((12, 12))
            for p, q, v in ((0, 6, E*A/l), (3, 9, G*J/l)): k[np.ix_([p, q], [p, q])] += v*np.array([[1, -1], [-1, 1]])
            for (w, t, sg), EI in (((2, 4, -1), E*Iy), ((1, 5, 1), E*Iz)): r = [w, t, w+6, t+6]; q = np.array([1, sg, 1, sg]); k[np.ix_(r, r)] += EI/l**3*np.array([[12, 6*l, -12, 6*l], [6*l, 4*l*l, -6*l, 2*l*l], [-12, -6*l, 12, -6*l], [6*l, 2*l*l, -6*l, 4*l*l]])*np.outer(q, q)
            x = d/l; R = np.array([x, np.cross([0, 0, 1.], x), [0, 0, 1.]]); O = np.array([[0, -zc, 0], [zc, 0, 0], [0, 0, 0]]); T = np.zeros((12, 12))      # centroid u = u + theta x r, r = (0,0,-zc)
            for h in (0, 6): T[h:h+3, h:h+3] = R; T[h:h+3, h+3:h+6] = R@O; T[h+3:h+6, h+3:h+6] = R
            q = np.r_[g.d(i), g.d(j)]; K[np.ix_(q, q)] += T.T@k@T; g.k[e] = (k@T, q, l, T)
        g.sup = []; mg = M['n']//2
        for gi in range(M['n']):
            for i in M['ends']:       # rigid link girder node - bearing top (both move as one), then link: local x vertical, y across, z along
                t, b = M['top'][i, gi], M['bot'][i, gi]; m_ = M['grid'][i][M['jg'][gi]]; r = g.nd[t]-g.nd[m_]; q = np.r_[g.d(m_), g.d(t)]; B = np.zeros((6, 12)); B[:, 6:] = np.eye(6); B[:, :6] = -np.eye(6); B[:3, 3:6] -= np.array([[0, r[2], -r[1]], [-r[2], 0, r[0]], [r[1], -r[0], 0]]); K[np.ix_(q, q)] += 1e10*B.T@B
                S = np.array([1e9 if i == M['ends'][0] else 100., 1e9 if gi == mg else 100., 1e9, 100., 100., 100.]); q = g.d(t); K[q, q] += S; g.sup.append((gi, i, q, S)); K[g.d(b), g.d(b)] += 1
        g.K = K; g.inv = np.linalg.inv(K)
    def d(g, n): i = 6*g.ix[n]; return np.arange(i, i+6)
    def eq(g, e, a, p, ecc=0.):
        """nodal loads of a vertical force p (up +) at a from I of element e, ecc = +Y side of the load"""
        l = g.k[e][2]; b = l-a; r = np.zeros(12); r[[2, 8]] = p*b*b*(3*a+b)/l**3, p*a*a*(a+3*b)/l**3; r[[4, 10]] = -p*a*b*b/l/l, p*a*a*b/l/l; r[[3, 9]] = p*ecc*b/l, p*ecc*a/l; return r
    def forces(g, F, fe):
        """end forces of the girder elements: for each girder arrays at the nodes: moment (sagging +), shear left and right of the node, torsion"""
        U = g.inv@F; out = []
        for ge in g.M['gird']:
            I, J = [], []
            for e in ge: k, q, l, T = g.k[e]; f = k@U[q]-np.linalg.solve(T.T, fe.get(e, np.zeros(12))); I.append(f[:6]); J.append(f[6:])
            I, J = np.array(I), np.array(J); out.append(dict(M=np.r_[I[:, 4], -J[-1:, 4]], VI=I[:, 2], VJ=-J[:, 2], T=np.r_[-I[:, 3]]))
        R = [(gi, i, -(S*U[q])) for gi, i, q, S in g.sup]; return out, R
    def beam(g, rows):
        """rows: element, load per m along the element (up +), eccentricity to +Y, start and end as fraction of the element"""
        F = np.zeros(g.N); fe = {}
        for e, w, ecc, a, b in rows:
            l = g.k[e][2]; n = 8; h = (b-a)*l/n
            for x in a*l+(np.arange(n)+.5)*h: r = g.eq(e, x, w*h, ecc); fe[e] = fe.get(e, 0)+r
        for e, r in fe.items(): F[g.k[e][1]] += r
        return F, fe
    def point(g, gi, x, p=-1.):
        """force on the girder line gi at x"""
        X = g.M['X']; i = min(max(int(np.searchsorted(X, x)-1), 0), len(X)-2); e = g.M['gird'][gi][i]; r = g.eq(e, x-X[i], p); F = np.zeros(g.N); F[g.k[e][1]] += r; return F, {e: r}
    def wheel(g, x, y, p=-1.):
        """force on the slab strips: shared between the two strips next to x (the MIDAS CROSS method)"""
        M = g.M; ln = sorted(M['wl']); xs = [M['X'][i] for i in ln]; j = min(max(int(np.searchsorted(M['YS'], y)-1), 0), len(M['YS'])-2); F = np.zeros(g.N)
        if x <= xs[0]: w = [(0, 1.)]
        elif x >= xs[-1]: w = [(len(xs)-1, 1.)]
        else: k = int(np.searchsorted(xs, x)); t = (x-xs[k-1])/(xs[k]-xs[k-1]); w = [(k-1, 1-t), (k, t)]
        for k, v in w: e = M['strip'][k*(len(M['YS'])-1)+j] if len(M['strip']) else None; F[g.k[e][1]] += g.eq(e, y-M['YS'][j], p*v)
        return F, {}
def vehicle(v): W, sp = VEH[v]; return np.array(W, float), np.r_[0, np.cumsum(sp)]
def file_loads(t, fr):
    """beam loads of the written text: case -> rows for beam(), vertical loads only"""
    from check_mct import parse, F; o = {}; cur = None
    for k, a, d in parse(t):
        if k == '*USE-STLD': cur = a
        if k == '*BEAMLOAD' and cur:
            for l in d:
                v = F(l); e = int(v[0]); i = 11 if v[5] == 'YES' else 10
                if v[3] == 'GZ': o.setdefault(cur, []).append((e, float(v[i+1])*1000, float(v[8])/1000 if v[5] == 'YES' else 0., float(v[i]), float(v[i+2])))
    return o
def file_nodes(t, fr):
    """nodal loads of the written text: case -> load vector (kN, m)"""
    from check_mct import parse, F; o = {}; cur = None
    for k, a, d in parse(t):
        if k == '*USE-STLD': cur = a
        if k == '*CONLOAD' and cur:
            for l in d: v = F(l); q = np.array([float(x) for x in v[1:7]]); q[3:] /= 1000; o.setdefault(cur, np.zeros(fr.N))[fr.d(int(v[0]))] += q
    return o
def file_shares(t):
    """arrangement -> [(vehicle, girder, factor)] read from the combinations, moving cases and lanes of the written text"""
    from check_mct import parse, F; B = {k: d for k, a, d in parse(t)}; lane, case, o = {}, {}, {}
    for l in B['*LINELANE(ID)']:
        v = F(l)
        if v[0].startswith('NAME='): cur = v[0][5:]; lane[cur] = []
        else: v = [x for x in v if x]; lane[cur] += [(int(v[i]), float(v[i+3])) for i in range(0, len(v), 6)]
    for l in B['*MVLDCASE(ID)']:
        v = F(l)
        if v[0].startswith('NAME='): cur = v[0][5:]
        else: case[cur] = ({'Class A': 'A', 'Class 70R': 'RW', 'Special Vehicle': 'SV'}[v[3]], lane[v[4]])
    for l in B['*LOADCOMB']:
        v = F(l)
        if v[0].startswith('NAME='): cur = v[0][5:]
        elif cur.startswith('LL-ARR'): o.setdefault(cur, []).extend((*case[b], float(c)) for a, b, c in zip(v[::3], v[1::3], v[2::3]))
    return o
def main():
    """python frame_check.py --span 40 : with slab strips and girder-only side by side"""
    import argparse; from make_mct import pick, model, write; a = argparse.ArgumentParser(); a.add_argument('--span', type=float, default=40.); a.add_argument('--file'); o = a.parse_args()
    P, s, cab, DF = pick(argparse.Namespace(span=o.span, width=None, n=None, sv=None, option=None, set=[], book=None, girder_only=True)); FM, GM = model(P, s, cab, DF), model(P, s, cab, DF, True); tf, tg = '\n'.join(write(FM)), '\n'.join(write(GM))
    if o.file: tg = open(o.file, encoding='cp1252').read()
    A, B = Frame(FM), Frame(GM); Lg, n = GM['Lg'], GM['n']; X = np.array(GM['X']); N = len(X)-1; at = lambda x: int(np.argmin(abs(X-x))); L = GM['L']; ib = at(P['proj'])
    for c in ('WET CONC.', 'SIDL WC.1', 'SIDL CB.1'):
        for nm, fr, t in (('with slab  ', A, tf), ('girder-only', B, tg)):
            F_, fe = fr.beam(file_loads(t, fr).get(c, [])); f, R = fr.forces(F_+file_nodes(t, fr).get(c, 0), fe); print('%-10s %s reaction %.1f kN, midspan M %s kNm, torsion %s kNm, bearing kN %s' % (c, nm, sum(r[2][2] for r in R), [round(float(z['M'][N//2])) for z in f], [round(float(abs(z['T']).max())) for z in f], [round(float(r[2][2])) for r in R]))
    gx = np.arange(0, Lg+1e-9, .2); rs = lambda fr, q: np.array([np.r_[g['M'][:-1], g['VI'], g['VJ']] for g in fr.forces(*q)[0]])
    IB = [np.array([rs(B, B.point(g, x)) for x in gx]) for g in range(n)]; IA = {y: np.array([rs(A, A.wheel(x, y)) for x in gx]) for y in {round(y+u, 4) for (t, y) in FM['lane'] for u in WH[t][1]}}
    def env(I, v):
        W, p = vehicle(v); hi = np.zeros(I.shape[1:]); lo = hi.copy()
        for pp in (p, p[-1]-p):
            for x0 in np.arange(-p[-1], Lg, .2):
                x = x0+pp; on = (x >= 0) & (x <= Lg); u = x[on]/.2; i = np.minimum(u.astype(int), len(gx)-2); w = (u-i)[:, None, None]; r = ((I[i]*(1-w)+I[i+1]*w)*W[on][:, None, None]).sum(0); hi = np.maximum(hi, r); lo = np.minimum(lo, r)
        return hi, lo
    f_ = {'A': 1+impact('A', L), 'R': 1+impact('RW', L), 'RW': 1+impact('RW', L), 'SV': 1.0}; mx = {}
    def keep(k, hi, lo):
        h, l = mx.get(k, (0, 0)); mx[k] = np.maximum(h, hi), np.minimum(l, lo)
    for red, cs in FM['comb']:
        e = [(env(sum(IA[round(y+u, 4)] for u in WH[t][1])/2, {'A': 'A', 'R': 'RW'}[t]), f_[t]) for t, ys, sc in (next(k for k, v in FM['case'].items() if v == c) for c in cs) for y in ys]; keep('slab', red*sum(h*q for (h, l), q in e), red*sum(l*q for (h, l), q in e))
    gi = {tuple(g): i for i, g in enumerate(GM['gird'])}; ce = {}
    for nm, r in file_shares(tg).items():
        hi = lo = 0
        for v, ln, c in r:
            g = gi[tuple(e for e, _ in ln)]
            if (v, g) not in ce: ce[v, g] = env(IB[g], v)
            hi = hi+c*(1+ln[0][1])*ce[v, g][0]; lo = lo+c*(1+ln[0][1])*ce[v, g][1]
        print(nm, [(v, gi[tuple(e for e, _ in ln)]+1, c) for v, ln, c in r]); keep('go', hi, lo)
    st = GM['q']['st']; print('\nLive load with impact, no load factor: engine | model with slab strips | girder-only file   (outer girder, inner girder)')
    for z in st:
        x = P['proj']+z['x'] if 'x' in z else None; 
        if x is None: x = P['proj']+stations(P, L)[st.index(z)]
        i = at(x); V = lambda k, g: max(max(abs(mx[k][e][g][N+i]) for e in (0, 1)), max(abs(mx[k][e][g][2*N+max(i-1, 0)]) for e in (0, 1)) if i > ib else 0)
        print('x %5.2f m (node %5.2f)  M %5.0f | %5.0f %5.0f | %5.0f %5.0f     V %4.0f | %4.0f %4.0f | %4.0f %4.0f' % (x-P['proj'], X[i]-P['proj'], z['ML'], mx['slab'][0][0][i], mx['slab'][0][1][i], mx['go'][0][0][i], mx['go'][0][1][i], z['VL'], V('slab', 0), V('slab', 1), V('go', 0), V('go', 1)))
    # first periods with the same mass on the girder nodes
    w = (GM['tot']['sw']+GM['tot']['wet']+GM['tot']['cb']+GM['tot']['wc'])/n/Lg/9.81
    for nm, fr in (('with slab  ', A), ('girder-only', B)):
        m = np.zeros(fr.N); tr = np.r_[X[1]-X[0], X[2:]-X[:-2], X[-1]-X[-2]]/2
        for g in range(n):
            for i in range(len(X)): m[fr.d(fr.M['grid'][i][fr.M['jg'][g]])[:3]] += w*tr[i]
        k = np.flatnonzero(m); q = np.sqrt(m[k]); H = fr.inv[np.ix_(k, k)]*q[:, None]*q; va, ve = np.linalg.eigh((H+H.T)/2); T = 2*np.pi*np.sqrt(np.maximum(va[::-1], 0)); ve = ve[:, ::-1]; o = []
        for d in range(3): p = ve[d::3, :].T@q[d::3]; e = p**2/(q[d::3]**2).sum(); j = int(e.argmax()); o.append('%s T %.3f s (%.0f %% mass)' % ('XYZ'[d], T[j], 100*e[j]))
        print(nm, '; '.join(o))
if __name__ == '__main__': main()
