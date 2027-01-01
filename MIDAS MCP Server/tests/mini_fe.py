"""A small 3D frame program, written only to test the server: beams, elastic links, rigid links, springs, supports, static loads. It answers result tables like MIDAS."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('MIDAS_MAPI_KEY', 'test-key')
import checks
def T12(R): t = np.zeros((12, 12)); [t.__setitem__((slice(3*i, 3*i+3), slice(3*i, 3*i+3)), R) for i in range(4)]; return t
def kbeam(L, E, G, A, Iy, Iz, J):
    k = np.zeros((12, 12))
    for a, b, v in ((0, 6, E*A/L), (3, 9, G*J/L)): k[a, a] += v; k[b, b] += v; k[a, b] -= v; k[b, a] -= v
    for (v1, r1, v2, r2), I, s in (((1, 5, 7, 11), Iz, 1), ((2, 4, 8, 10), Iy, -1)):
        d = (v1, r1, v2, r2); q = E*I/L**3*np.array([[12, 6*L*s, -12, 6*L*s], [6*L*s, 4*L*L, -6*L*s, 2*L*L], [-12, -6*L*s, 12, -6*L*s], [6*L*s, 2*L*L, -6*L*s, 4*L*L]])
        for i in range(4):
            for j in range(4): k[d[i], d[j]] += q[i, j]
    return k
class Frame:
    def __init__(self, db):
        self.M = M = checks.Model(None, {**{t: {} for t in ('GRUP', 'MATL', 'SECT', 'THIK', 'CONS', 'NSPR', 'ELNK', 'RIGD', 'FRLS', 'STLD', 'BODF', 'CNLD', 'BMLD', 'PRES', 'ETMP', 'STMP', 'GTMP', 'BTMP', 'NTMP', 'TDPL', 'SDSP')}, **db})
        M.m = type('m', (), {'call': lambda *a, **k: {}})(); self.n = {k: i for i, k in enumerate(M.X)}; N = 6*len(self.n); K = np.zeros((N, N)); self.el = {}; A = checks.areas(M); d = lambda *n: np.r_[tuple(np.arange(6*self.n[x], 6*self.n[x]+6) for x in n)]
        for i, e in M.good().items():
            if e['TYPE'] not in ('BEAM', 'TRUSS', 'TENSTR', 'COMPTR'): continue
            a, b = M.points(e); L = np.linalg.norm(b-a); R = checks.beam_axes(a, b, float(e.get('ANGLE') or 0)); ar = A.get(str(e['SECT']), 1.0); bar = e['TYPE'] != 'BEAM'; k = kbeam(L, 3e7, 1.2e7, ar, *[0 if bar else x for x in (ar**2/12, ar**2/12, ar**2/8)]); T = T12(R); q = d(*M.nodes(e)); K[np.ix_(q, q)] += T.T@k@T; self.el[i] = (k, T, q, L, R)
        big = 1e12
        for r in M['ELNK'].values():
            a, b = M.X[r['NODE'][0]], M.X[r['NODE'][1]]; L = np.linalg.norm(b-a); R = checks.beam_axes(a, b, float(r.get('ANGLE') or 0)) if L > 1e-9 else np.eye(3); s = [big]*6 if r['LINK'] == 'RIGID' else [big if f else v for f, v in zip(r['R_S'], r['SDR'])]
            B = np.zeros((6, 12)); B[:, 6:] = np.eye(6); B[:, :6] = -np.eye(6); far = r['LINK'] != 'GEN' or bool(r.get('bSHEAR')); B[1, 5] = -L*far; B[2, 4] = L*far                      # a general link without a place for the shear spring passes no moment (Civil NX, 30-12-2026)
            T = T12(R); q = d(*r['NODE']); K[np.ix_(q, q)] += T.T@B.T@np.diag(s)@B@T
        for k, r in M.items('RIGD'):
            for s in r['S_NODE']:
                v = M.X[s]-M.X[k]; B = np.zeros((6, 12)); B[:, 6:] = np.eye(6); B[:, :6] = -np.eye(6); B[:3, 3:6] = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); D = np.diag([big if c == '1' else 0 for c in str(r['DOF']).rjust(6, '0')]); q = d(k, s); K[np.ix_(q, q)] += B.T@D@B
        self.K0 = K.copy(); self.sup = {}
        for k, r in M.items('CONS'):
            for i in range(6):
                if r['CONSTRAINT'][i] == '1': K[6*self.n[k]+i, 6*self.n[k]+i] += 1e14; self.sup.setdefault(k, set()).add(i)
        for k, r in M.items('NSPR'):
            for i in range(6): v = big if r['F_S'][i] else r['SDR'][i]; K[6*self.n[k]+i, 6*self.n[k]+i] += v
        for i in range(N):
            if K[i, i] == 0: K[i, i] = 1
        self.K = K; self.cache = {}
    def solve(self, case):
        if case in self.cache: return self.cache[case]
        M = self.M; F = np.zeros(len(self.K)); fix = {i: np.zeros(12) for i in self.el}
        for k, x in M.items('CNLD'):
            if x['LCNAME'] == case: F[6*self.n[k]:6*self.n[k]+6] += [x.get(c, 0) for c in ('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ')]
        def spread(i, w):                                                                              # w: global load per length, equal
            k, T, q, L, R = self.el[i]; p = R@w; f = np.array([p[0]*L/2, p[1]*L/2, p[2]*L/2, 0, -p[2]*L*L/12, p[1]*L*L/12, p[0]*L/2, p[1]*L/2, p[2]*L/2, 0, p[2]*L*L/12, -p[1]*L*L/12])*([1, 1, 1, 0, 0, 0]*2 if self.M.E[i]['TYPE'] != 'BEAM' else 1); F[q] += T.T@f; fix[i] -= f
        for i, x in M.items('BMLD'):
            if x['LCNAME'] == case:
                k, T, q, L, R = self.el[i]; v = np.eye(3)[checks.AX[x['DIRECTION']]] if x['DIRECTION'] in checks.AX else R[checks.LX[x['DIRECTION']]]
                if x['TYPE'] in ('UNILOAD', 'CONLOAD') and not (x['TYPE'] == 'UNILOAD' and x['D'][:2] == [0, 1] and x['P'][0] == x['P'][1]):
                    D, P = x['D'], x['P']; pts = [(d, w) for d, w in zip(D, P) if w] if x['TYPE'] == 'CONLOAD' else []
                    if x['TYPE'] == 'UNILOAD':                                                             # straight between the places: Gauss points
                        for j in range(3):
                            if D[j+1] > D[j]: h = D[j+1]-D[j]; pts += [(D[j]+h*(1+g)/2, (P[j]+(P[j+1]-P[j])*(1+g)/2)*h*L*c/2) for g, c in zip(*np.polynomial.legendre.leggauss(4))]
                    p = R@v; f = np.zeros(12); bar = M.E[i]['TYPE'] != 'BEAM'
                    for s, w in pts:
                        n1, n2, h1, h2 = (1-s, s, 0, 0) if bar else (1-3*s*s+2*s**3, 3*s*s-2*s**3, L*(s-2*s*s+s**3), L*(s**3-s*s)); f += w*np.array([p[0]*(1-s), p[1]*n1, p[2]*n1, 0, -p[2]*h1, p[1]*h1, p[0]*s, p[1]*n2, p[2]*n2, 0, -p[2]*h2, p[1]*h2])
                    F[q] += T.T@f; fix[i] -= f; continue
                assert x['D'][:2] == [0, 1] and x['P'][0] == x['P'][1], x
                m = np.zeros(3)
                if x['TYPE'] == 'UNILOAD':
                    spread(i, v*x['P'][0])
                    if not x.get('USE_ECCEN') or not x['I_END']: continue
                    assert x['ECCEN_TYPE'] == 1 and not x['USE_J_END'] and M.E[i]['TYPE'] == 'BEAM', x; u = np.eye(3)[checks.AX[x['ECCEN_DIR']]] if x['ECCEN_DIR'] in checks.AX else R[checks.LX[x['ECCEN_DIR']]]; m = R@np.cross(x['I_END']*u, v*x['P'][0])          # force beside the axis = force + even moment
                else: m = R@v*x['P'][0]
                f = np.array([0, -m[2], m[1], m[0]*L/2, 0, 0, 0, m[2], -m[1], m[0]*L/2, 0, 0]); F[q] += T.T@f; fix[i] -= f
        for i, x in M.items('BTMP'):                                                                    # free bending and lengthening of an outline section, held by the ends of the beam
            if x['LCNAME'] == case and not x['bPSC'] and x['REF'] == 'Top':
                import loads; k, T, q, L, R = self.el[i]; s = M['SECT'][str(M.E[i]['SECT'])]['SECT_BEFORE']['SECT_I']; P = [(1, [(float(p['X']), float(p['Y'])) for p in s['OUTER_POLYGON'][0]['VERTEX']])]; c = loads.curvature(P, x['vSECTTMP'], 1.2e-5); free = np.zeros(12); free[4], free[10] = c*L/2*-1, c*L/2; f = k@free; F[q] += T.T@f; fix[i] -= f
        A = checks.areas(M); den = {k: r['PARAM'][0].get('DEN', 25) for k, r in M['MATL'].items()}
        for r in M['BODF'].values():
            if r['LCNAME'] == case:
                for i in self.el: e = M.E[i]; spread(i, np.array(r['FV'], float)*A.get(str(e['SECT']), 1.0)*den[str(e['MATL'])])
        u = np.linalg.solve(self.K, F); self.cache[case] = u, F, fix; return self.cache[case]
    def table(self, a):
        """Answer of /post/TABLE for the cases of the model"""
        k = a['TABLE_TYPE']; out = []; ids = (a.get('NODE_ELEMS') or {}).get('KEYS'); names = [c for c in a.get('LOAD_CASE_NAMES') or [r['NAME']+'(ST)' for r in self.M['STLD'].values()] if c.endswith('(ST)')]
        for c in names:
            c = c[:-4]
            if c not in {r['NAME'] for r in self.M['STLD'].values()}: return None
            u, F, fix = self.solve(c); r = self.K0@u-F
            if k == 'REACTIONG': out += [[len(out)+1, n, c]+[round(r[6*self.n[n]+i], 6) if i in s else 0 for i in range(6)] for n, s in self.sup.items()]
            elif k == 'DISPLACEMENTG': out += [[len(out)+1, n, c]+['%.9e' % x for x in u[6*i:6*i+6]] for n, i in self.n.items() if not ids or n in ids]
            elif k == 'BEAMFORCE':
                for i, (kk, T, q, L, R) in self.el.items():
                    if ids and i not in ids: continue
                    f = kk@T@u[q]+fix[i]; n = self.M.nodes(self.M.E[i]); out += [[0, i, c, 'I[%d]' % n[0], -f[0], -f[1], -f[2], -f[3], f[4], f[5]], [0, i, c, 'J[%d]' % n[1], f[6], f[7], f[8], f[9], -f[10], -f[11]]]
            else: return None
        return ({'REACTIONG': ['Index', 'Node', 'Load', 'FX', 'FY', 'FZ', 'MX', 'MY', 'MZ'], 'DISPLACEMENTG': ['Index', 'Node', 'Load', 'DX', 'DY', 'DZ', 'RX', 'RY', 'RZ']}.get(k, ['Index', 'Elem', 'Load', 'Part', 'Axial', 'Shear-y', 'Shear-z', 'Torsion', 'Moment-y', 'Moment-z']), out) if out else None
