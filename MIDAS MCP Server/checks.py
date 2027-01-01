"""Checks of the open model before the analysis, of the loads, and of the results after it. Geometry in the units of the model."""
import math, re
from collections import Counter, defaultdict
import numpy as np
import results
from core import midas
from midas_client import MidasError
LINE = ('BEAM', 'TRUSS', 'TENSTR', 'COMPTR'); PLANE = ('PLATE', 'PLSTRS', 'WALL')
unitv = lambda v: v/np.linalg.norm(v) if np.linalg.norm(v) > 1e-12 else v
def beam_axes(a, b, beta=0):
    """Local x, y, z of a line element as MIDAS defines them: z upward; for a vertical line z along global X."""
    x = unitv(b-a); z = np.array([1., 0, 0]) if abs(x[2]) > 1-1e-6 else unitv(np.array([0, 0, 1.])-x[2]*x); y = np.cross(z, x); c, s = math.cos(math.radians(beta)), math.sin(math.radians(beta)); return np.array([x, c*y+s*z, c*z-s*y])
def plate_axes(P):
    """Local x from the middle of side N1-N4 to the middle of N2-N3 (triangle: N1 to N2), z = normal in the order of the nodes."""
    if len(P) == 4: x = (P[1]+P[2])/2-(P[0]+P[3])/2; n = np.cross(P[2]-P[0], P[3]-P[1])
    else: x = P[1]-P[0]; n = np.cross(P[1]-P[0], P[2]-P[0])
    z = unitv(n); x = unitv(x-np.dot(x, z)*z); return np.array([x, np.cross(z, x), z])
def area(P): return np.linalg.norm(np.cross(P[2]-P[0], P[3]-P[1]))/2 if len(P) == 4 else np.linalg.norm(np.cross(P[1]-P[0], P[2]-P[0]))/2

class Model:
    """Tables are read once, when they are first used."""
    def __init__(self, m=midas, T=None): self.m = m; self.T = dict(T or {}); self.X = {int(k): np.array([float(r.get(c) or 0) for c in 'XYZ']) for k, r in self['NODE'].items()}; self.E = {int(k): r for k, r in self['ELEM'].items()}
    def __getitem__(self, t):
        if t not in self.T: self.T[t] = self.m.table(t)
        return self.T[t]
    def nodes(self, e): return [int(n) for n in e.get('NODE') or [] if n]
    def points(self, e): return [self.X[n] for n in self.nodes(e)]
    def good(self): return {i: e for i, e in self.E.items() if self.nodes(e) and all(n in self.X for n in self.nodes(e))}
    def items(self, t):
        for k, r in self[t].items():
            for x in r.get('ITEMS') or []: yield int(k), x
    def size(self): p = np.array(list(self.X.values())); return float(np.linalg.norm(p.max(0)-p.min(0))) if len(p) else 0

class Joined:
    def __init__(self): self.p = {}
    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a: self.p[a] = self.p[self.p[a]]; a = self.p[a]
        return a
    def join(self, a, b): self.p[self.find(a)] = self.find(b)
def some(L, n=8): L = list(L); return ', '.join(map(str, L[:n]))+(' and %d more' % (len(L)-n) if len(L) > n else '')
def flags(s, n=6): s = str(s or ''); return [c == '1' for c in s[:n].ljust(n, '0')]

def stage_supports(now):
    """Construction stages: are the supports active, with their nodes? Civil NX stops with "Boundary Condition has not been defined" when a stage has beams but no support (real program, 01-01-2027). now(table) -> records. Returns errors, warnings"""
    E = now('ELEM'); G = {r.get('NAME'): (set(map(int, r.get('N_LIST') or [])) | {int(n) for e in r.get('E_LIST') or [] for n in (E.get(str(e)) or {}).get('NODE') or [] if n}, bool(r.get('E_LIST'))) for r in now('GRUP').values()}; S = []
    for t in ('CONS', 'NSPR', 'GSPR', 'HSPT'):
        for k, r in now(t).items(): S += [(int(k), x.get('GROUP_NAME') or '') for x in r.get('ITEMS') or [r] if t != 'CONS' or any(flags(x.get('CONSTRAINT')))]
    if not S or any(now(t) for t in ('ESSF', 'PSSF')) or any(not g for _, g in S): return [], []          # springs under surfaces, or supports without a group: not judged here
    act, on, w = set(), set(), []
    for _, r in sorted(now('STAG').items(), key=lambda x: int(x[0])):
        act = (act | {a.get('GRUP_NAME') for a in r.get('ACT_ELEM') or []})-{a.get('GRUP_NAME') for a in r.get('DACT_ELEM') or []}; on = (on | {a.get('BNGR_NAME') for a in r.get('ACT_BNGR') or []})-{a.get('BNGR_NAME') if isinstance(a, dict) else a for a in r.get('DACT_BNGR') or []}
        if not any(G.get(g, (0, False))[1] for g in act): continue
        N = {n for g in act for n in G.get(g, ((), 0))[0]}; mine = {n for n, g in S if g in on}
        if not mine: return ['Stage %s: no support is active. The supports are in the boundary group(s) %s; activate them in this stage (active now: %s).' % (r.get('NAME'), ', '.join(sorted({g for _, g in S})), ', '.join(sorted(map(str, on))) or 'none')], w
        if not mine & N: return ['Stage %s: the support nodes %s are in no active structure group, so MIDAS leaves the supports out. Put these nodes into the structure group of the beams they carry.' % (r.get('NAME'), some(sorted(mine)))], w
        if mine-N and not w: w.append('Stage %s: support nodes that are in no active structure group yet: %s' % (r.get('NAME'), some(sorted(mine-N))))
    return [], w

def restraint(M):
    """Rigid body check: every connected part is one stiff body, held by supports, springs and elastic links. Returns [text of each free movement], parts"""
    U = Joined(); note = []
    for i, e in M.good().items():
        n = M.nodes(e)
        for q in n[1:]: U.join(n[0], q)
    used = {n for e in M.good().values() for n in M.nodes(e)}; stiff = []
    for k, r in M.items('RIGD'):
        d = str(r.get('DOF', '')).rjust(6, '0')
        for s in r.get('S_NODE') or []:
            if d == '111111': U.join(k, int(s))
            else: stiff.append((k, int(s), np.eye(3), [c == '1' for c in d[:6]]))
        used |= {k} | {int(s) for s in r.get('S_NODE') or []}
    L = M['ELNK']
    for r in L.values():
        a, b = [int(x) for x in r['NODE'][:2]]
        if a not in M.X or b not in M.X: continue
        if r.get('LINK') in ('RIGID', 'SADDLE'): U.join(a, b); used |= {a, b}
    for r in L.values():
        a, b = [int(x) for x in r['NODE'][:2]]
        if a not in M.X or b not in M.X or r.get('LINK') in ('RIGID', 'SADDLE'): continue
        used |= {a, b}; R = beam_axes(M.X[a], M.X[b], float(r.get('ANGLE') or 0)) if np.linalg.norm(M.X[b]-M.X[a]) > 1e-9 else np.eye(3); s = r.get('SDR') or [0]*6; f = r.get('R_S') or [False]*6
        stiff.append((a, b, R, [bool(f[i]) or bool(s[i]) for i in range(6)] if r.get('LINK') != 'MULTI LINEAR' else [i == r.get('DIR', 0) for i in range(6)]))
    held = {}
    for k, r in M.items('CONS'): held[k] = [a or b for a, b in zip(held.get(k, [False]*6), flags(r.get('CONSTRAINT')))]
    for k, r in M.items('NSPR'):
        s = r.get('SDR') or [0]*6; f = r.get('F_S') or [False]*6; q = [bool(f[i]) or bool(s[i]) for i in range(6)]
        if r.get('TYPE') in ('COMP', 'TENS'): d = r.get('DIR', 0); q = [i == (d//2 if isinstance(d, int) and d < 6 else -1) for i in range(6)]
        held[k] = [a or b for a, b in zip(held.get(k, [False]*6), q)]
    if M['SKEW']: note.append('Node local axes (skew) are taken as global axes in this check.')
    if M['GSPR'] if 'GSPR' in M.T else False: note.append('General springs are not counted.')
    B = {}
    for n in used: B.setdefault(U.find(n), []).append(n)
    if len(B) > 150: return ['%d separate parts: too many for the movement check' % len(B)], B, note
    ix = {b: i for i, b in enumerate(B)}; c0 = np.mean([M.X[n] for n in used if n in M.X], axis=0) if used else np.zeros(3); s0 = M.size() or 1; A = []
    def row(n, ax, rot):
        """movement of node n in direction ax as function of the 6 movements of its body"""
        v = np.zeros(6*len(B)); i = 6*ix[U.find(n)]
        if rot: v[i+3:i+6] = ax
        else: v[i:i+3] = ax; v[i+3:i+6] = np.cross((M.X[n]-c0)/s0, ax)
        return v
    for n, f in held.items():
        if n in used and n in M.X: A += [row(n, np.eye(3)[i % 3], i > 2) for i in range(6) if f[i]]
    for a, b, R, f in stiff:
        if a in M.X and b in M.X:
            for i in range(6):
                if not f[i]: continue
                v = row(b, R[i % 3], i > 2)-row(a, R[i % 3], i > 2)
                if i < 3: w = np.zeros(6*len(B)); k = 6*ix[U.find(a)]; w[k+3:k+6] = np.cross((M.X[b]-M.X[a])/s0, R[i]); v = v-w              # link length turns with its first end
                A.append(v)
    n = 6*len(B); o = []
    if n:
        if A: _, s, V = np.linalg.svd(np.array(A), full_matrices=True); r = int((s > 1e-7*s[0]).sum()) if len(s) else 0; N = V[r:]
        else: N = np.eye(n)
        seen = {}
        for b, i in ix.items():
            q = N[:, 6*i:6*i+6]; u, s, v = np.linalg.svd(q, full_matrices=False) if len(q) else (0, [], []); d = [('moves in %s' % 'XYZ'[k] if k < 3 else 'turns about %s' % 'XYZ'[k-3]) for w, y in zip(s, v) if w > 1e-3 for k in [int(np.argmax(abs(y)))]]
            if d: seen[b] = sorted(set(d))
        if len(N): o = ['%d free movement(s) in total' % len(N)]+['part with node %s (%d nodes): %s' % (min(B[b]), len(B[b]), ', '.join(d)) for b, d in list(seen.items())[:12]]
    return o, B, note

def plates(M, only=None):
    """Quality of every plate"""
    R = {}; edges = defaultdict(list); P = {i: e for i, e in M.good().items() if e.get('TYPE') in PLANE and (only is None or i in only)}
    for i, e in P.items():
        n = M.nodes(e); X = M.points(e); k = len(n); L = [np.linalg.norm(X[(j+1) % k]-X[j]) for j in range(k)]
        if min(L) < 1e-9 or area(X) < 1e-12: R[i] = {'bad': 'no area'}; continue
        ang = []; ax = plate_axes(X)
        for j in range(k): a, b = X[j-1]-X[j], X[(j+1) % k]-X[j]; w = math.degrees(math.acos(max(-1, min(1, np.dot(a, b)/np.linalg.norm(a)/np.linalg.norm(b))))); ang.append(360-w if np.dot(np.cross(b, a), ax[2]) < 0 else w)
        warp = math.degrees(math.acos(min(1, abs(np.dot(unitv(np.cross(X[1]-X[0], X[2]-X[0])), unitv(np.cross(X[2]-X[0], X[3]-X[0]))))))) if k == 4 else 0
        m1, m2 = ((np.linalg.norm((X[1]+X[2]-X[0]-X[3])/2), np.linalg.norm((X[2]+X[3]-X[0]-X[1])/2)) if k == 4 else (max(L), 2*area(X)/max(L)))
        R[i] = {'aspect': max(m1, m2)/max(min(m1, m2), 1e-12), 'min_angle': min(ang), 'max_angle': max(ang), 'warp': warp, 'area': area(X), 'axes': ax, 'size': max(L)}
        for j in range(k): a, b = n[j], n[(j+1) % k]; edges[min(a, b), max(a, b)].append((i, a < b))
    return P, R, edges
def mesh(M, aspect=4, angle=(40, 140), warp=5, jump=3, only=None):
    P, R, E = plates(M, only); o = {'plates': len(P), 'errors': [], 'warnings': []}
    if not P: return dict(o, note='The model has no plate elements.')
    G = {i: r for i, r in R.items() if 'bad' not in r}; bad = [i for i, r in R.items() if 'bad' in r]
    if bad: o['errors'].append('Plates without area: '+some(bad))
    x = [i for i, r in G.items() if r['max_angle'] >= 180]
    if x: o['errors'].append('Plates with crossing or folded sides (node order): '+some(x))
    for t, f, w in (('longer than %g : 1' % aspect, lambda r: r['aspect'] > aspect, lambda r: r['aspect']), ('corner angle outside %g to %g degrees' % angle, lambda r: (r['min_angle'] < angle[0] or r['max_angle'] > angle[1]) and r['max_angle'] < 180, lambda r: max(90-r['min_angle'], r['max_angle']-90)), ('warped more than %g degrees' % warp, lambda r: r['warp'] > warp, lambda r: r['warp'])):
        b = sorted((i for i, r in G.items() if f(r)), key=lambda i: -w(G[i]))
        if b: o['warnings'].append('%d plates %s, worst first: %s' % (len(b), t, some(b)))
    flip = {x for v in E.values() if len(v) == 2 and v[0][1] == v[1][1] and v[0][0] in G and v[1][0] in G and abs(np.dot(G[v[0][0]]['axes'][2], G[v[1][0]]['axes'][2])) > .5 for x in (v[0][0], v[1][0])}
    if flip: o['errors'].append('Neighbour plates with opposite normal (top and bottom change places, sign of moments changes): '+some(sorted(flip)))
    many = [k for k, v in E.items() if len(v) > 2]
    if many: o['note_edges'] = '%d edges join more than 2 plates (webs, normal for boxes)' % len(many)
    turn = [k for k, v in E.items() if len(v) == 2 and v[0][0] in G and v[1][0] in G and abs(np.dot(G[v[0][0]]['axes'][2], G[v[1][0]]['axes'][2])) > .9 and abs(np.dot(G[v[0][0]]['axes'][0], G[v[1][0]]['axes'][0])) < .85]
    if turn: o['errors'].append('Neighbour plates with local x turned by more than 30 degrees, so Mxx and Myy change places there: elements '+some(sorted({x for k in turn for x in (E[k][0][0], E[k][1][0])})))
    big = [k for k, v in E.items() if len(v) == 2 and v[0][0] in G and v[1][0] in G and max(G[v[0][0]]['area'], G[v[1][0]]['area']) > jump**2*min(G[v[0][0]]['area'], G[v[1][0]]['area'])]
    if big: o['warnings'].append('%d places where the plate size changes by more than %g : 1' % (len(big), jump))
    B = [k for k, v in E.items() if len(v) == 1]; bn = sorted({n for k in B for n in k}); hang = []
    if B and bn:
        Q = np.array([M.X[n] for n in bn]); tol = 1e-4*float(np.median([r['size'] for r in G.values()] or [1]))
        for a, b in B:
            p, d = M.X[a], M.X[b]-M.X[a]; L = float(d@d); s = (Q-p)@d/L; near = np.linalg.norm(Q-p-s[:, None]*d, axis=1) < tol
            hang += [(bn[j], a, b) for j in np.nonzero(near & (s > 1e-3) & (s < 1-1e-3))[0]]
    if hang: o['errors'].append('Mesh is not joined: a node lies on the side of a plate that does not use it: '+some('node %d on side %d-%d' % h for h in hang))
    if G: o['summary'] = {'largest_aspect': round(max(r['aspect'] for r in G.values()), 2), 'smallest_angle': round(min(r['min_angle'] for r in G.values()), 1), 'largest_angle': round(max(r['max_angle'] for r in G.values()), 1), 'largest_warp_degrees': round(max(r['warp'] for r in G.values()), 2), 'area': round(sum(r['area'] for r in G.values()), 4)}
    o['good'] = not o['errors'] and not o['warnings']; return o

def preflight(M):
    err, warn, info = [], [], {}; X, E = M.X, M.E
    if not X: raise MidasError('The open model has no nodes.')
    u = next(iter(M['UNIT'].values()), {}); info['unit'] = u; S = M.size(); info.update(nodes=len(X), elements=dict(Counter(e.get('TYPE') for e in E.values())), largest_size=round(S, 3))
    long = {'M': 1, 'CM': 100, 'MM': 1000, 'FT': 3.28, 'IN': 39.4}.get(str(u.get('DIST')).upper())
    if long and not 1 < S/long < 5000: warn.append('The model is %.4g m large. Check the length unit (%s).' % (S/long, u.get('DIST')))
    # references
    P, m, s, t = {}, M['MATL'], M['SECT'], M['THIK']
    lost = [(i, n) for i, e in E.items() for n in M.nodes(e) if n not in X]
    if lost: err.append('Elements with nodes that do not exist: '+some('%d (node %d)' % x for x in lost))
    b = [i for i, e in E.items() if str(e.get('MATL')) not in m]
    if b: err.append('Elements without a valid material: '+some(b))
    b = [i for i, e in E.items() if e.get('TYPE') in LINE and str(e.get('SECT')) not in s]
    if b: err.append('Line elements without a valid section: '+some(b))
    b = [i for i, e in E.items() if e.get('TYPE') in PLANE and str(e.get('SECT')) not in t]
    if b: err.append('Plates without a valid thickness: '+some(b))
    for k, r in m.items():
        for p in r.get('PARAM') or []:
            if p.get('P_TYPE') == 2 and not p.get('ELAST'): err.append('Material %s (%s) has E = 0' % (k, r.get('NAME')))
            if p.get('P_TYPE') == 2 and not p.get('DEN'): warn.append('Material %s (%s) has no weight' % (k, r.get('NAME')))
    for n, T, F in (('materials', m, lambda e: e.get('MATL')), ('sections', s, lambda e: e.get('SECT') if e.get('TYPE') in LINE else None), ('thicknesses', t, lambda e: e.get('SECT') if e.get('TYPE') in PLANE else None)):
        q = set(T)-{str(F(e)) for e in E.values()}
        if q: info['unused_'+n] = some(sorted(q, key=int))
    # double nodes and elements, zero length
    tol = max(S*1e-6, 1e-9); H = defaultdict(list)
    for n, p in X.items(): H[tuple(np.round(p/tol/10).astype(np.int64))].append(n)
    dup = []
    for c, L in H.items():
        for d in np.ndindex(2, 2, 2):
            for a in L:
                for q in H.get(tuple(np.array(c)+d), []):
                    if a != q and (any(d) or a < q) and np.linalg.norm(X[a]-X[q]) < tol*10: dup.append((a, q))
    link = {tuple(sorted(map(int, r['NODE'][:2]))) for r in M['ELNK'].values()} | {tuple(sorted((k, int(q)))) for k, r in M.items('RIGD') for q in r.get('S_NODE') or []}
    free = [d for d in dup if tuple(sorted(d)) not in link]
    if free: err.append('Two nodes at the same place without a link between them (merge or link them): '+some('%d-%d' % d for d in free))
    c = defaultdict(list)
    for i, e in E.items(): c[e.get('TYPE') in PLANE, frozenset(M.nodes(e))].append(i)
    d = [v for k, v in c.items() if len(v) > 1 and k[1]]
    k = lambda i: (E[i].get('MATL'), E[i].get('SECT')); a = [v for v in d if len({k(i) for i in v}) < len(v)]; b = [v for v in d if v not in a]
    if a: err.append('Elements on top of each other: '+some('/'.join(map(str, v)) for v in a))
    if b: warn.append('Elements with other sections on the same nodes (right for a cross beam under a deck strip, wrong otherwise): '+some('/'.join(map(str, v)) for v in b))
    z = [i for i, e in M.good().items() if e.get('TYPE') in LINE and np.linalg.norm(M.points(e)[1]-M.points(e)[0]) < tol]
    if z: err.append('Line elements without length: '+some(z))
    used = {n for e in E.values() for n in M.nodes(e)} | {n for l in link for n in l}; loose = [n for n in X if n not in used]
    if loose: warn.append('%d nodes belong to no element: %s' % (len(loose), some(loose)))
    # restraint and links
    if E:
        mv, B, note = restraint(M); info['connected_parts'] = len(B); info['notes'] = note
        if mv: err.append('The structure is not held: '+'; '.join(mv))
        if len(B) > 1 and not M['ELNK'] and not mv: warn.append('%d separate parts without any link between them.' % len(B))
        w = [min(v) for k, v in B.items() if len(v) == 1]
        if w: warn.append('Links or supports on nodes without elements: '+some(w))
    held = {k: flags(r.get('CONSTRAINT')) for k, r in M.items('CONS')}; slave = Counter(int(q) for k, r in M.items('RIGD') for q in r.get('S_NODE') or [])
    two = [n for n, c in slave.items() if c > 1]
    if two: err.append('Nodes that are slave in more than one rigid link: '+some(two))
    chain = [n for n in slave if n in {k for k, _ in M.items('RIGD')}]
    if chain: warn.append('Slave nodes that are also master of another rigid link: '+some(chain))
    both = [int(q) for k, r in M.items('RIGD') for q in r.get('S_NODE') or [] if int(q) in held and any(a and b == '1' for a, b in zip(held[int(q)], str(r.get('DOF', '')).rjust(6, '0')))]
    if both: err.append('Slave nodes of rigid links that are also supported in the same direction: '+some(both))
    no = sorted({k for k, _ in M.items('CONS') if k not in X} | {k for k in slave if k not in X})
    if no: err.append('Supports or links on nodes that do not exist: '+some(no))
    for k, r in M['ELNK'].items():
        if len(set(r['NODE'][:2])) < 2: err.append('Elastic link %s joins a node with itself' % k)
        if r.get('LINK') == 'GEN' and not any(r.get('SDR') or []) and not any(r.get('R_S') or []): warn.append('Elastic link %s has no stiffness' % k)
    # releases
    for k, r in M.items('FRLS'):
        a, b = (flags(r.get(x), 7) for x in ('FLAG_I', 'FLAG_J'))
        for i, n in ((0, 'axial movement'), (3, 'torsion')):
            if a[i] and b[i]: err.append('Element %d is released for %s at both ends' % (k, n))
        if k in E and all(a[4:6]) and all(b[4:6]) and a[3] | b[3] and E[k].get('TYPE') == 'BEAM': pass
        if a[4] and b[4] and (a[2] or b[2]) or a[5] and b[5] and (a[1] or b[1]): err.append('Element %d is a mechanism: hinges at both ends and shear released' % k)
    # loads
    cases = {r.get('NAME'): r.get('TYPE') for r in M['STLD'].values()}; have = Counter()
    for t in ('CNLD', 'BMLD', 'PRES', 'ETMP', 'GTMP', 'BTMP', 'NTMP', 'SDSP'):
        g = [(k, x.get('LCNAME')) for k, x in M.items(t)]; have.update(n for _, n in g)
        b = {n for _, n in g if n not in cases}
        if b: err.append('%s uses load cases that do not exist: %s' % (t, some(map(str, b))))
        q = [k for k, _ in g if k not in (X if t in ('CNLD', 'NTMP', 'SDSP') else E)]
        if q: err.append('%s stands on %s that do not exist: %s' % (t, 'nodes' if t in ('CNLD', 'NTMP', 'SDSP') else 'elements', some(q)))
    sw = [r.get('LCNAME') for r in M['BODF'].values()]; have.update(sw); have.update(r.get('LCNAME') for r in M['STMP'].values()); have.update(x.get('LCNAME') for _, x in M.items('TDPL'))
    if len(sw) > 1: (err if len(set(sw)) < len(sw) else warn).append('Self weight is there %d times (%s). It must not be counted twice in a combination.' % (len(sw), ', '.join(map(str, sw))))
    if E and not sw: warn.append('No self weight in the model.')
    empty = [n for n in cases if not have[n]]
    if empty: warn.append('Load cases without loads: '+some(empty))
    st = next(iter(M['STYP'].values()), {})
    if st.get('bSELFWEIGHT') and any(c.get('LCNAME') in sw for r in M['LTOM'].values() for c in r.get('vLC') or []): err.append('Self weight is turned into mass twice: in Structure Type and in Loads to Masses')
    # stages
    G = {r.get('NAME'): r for r in M['GRUP'].values()}; act, seen = set(), set(); BG = {r.get('NAME') for r in M['BNGR'].values()}; LG = {r.get('NAME') for r in M['LDGR'].values()}; on = {'b': set(), 'l': set()}
    for r in (M['STAG'][k] for k in sorted(M['STAG'], key=int)):
        n = r.get('NAME')
        for a in r.get('ACT_ELEM') or []:
            g = a.get('GRUP_NAME')
            if g not in G: err.append('Stage %s: structure group "%s" does not exist' % (n, g)); continue
            el = {int(x) for x in G[g].get('E_LIST') or []}
            if not el: warn.append('Stage %s: group "%s" has no elements' % (n, g))
            if el & act: err.append('Stage %s: group "%s" has elements that are active already' % (n, g))
            act |= el; seen |= el
        for a in r.get('DACT_ELEM') or []:
            g = a.get('GRUP_NAME'); el = {int(x) for x in (G.get(g) or {}).get('E_LIST') or []}
            if g not in G or not el <= act: err.append('Stage %s: group "%s" is taken away but was not active' % (n, g))
            act -= el
        for key, name, have2, w in (('BNGR', 'BNGR_NAME', BG, 'b'), ('LOAD', 'LOAD_NAME', LG, 'l')):
            for a in r.get('ACT_'+key) or []:
                g = a.get(name)
                if g not in have2: err.append('Stage %s: %s group "%s" does not exist' % (n, 'boundary' if w == 'b' else 'load', g))
                if g in on[w]: err.append('Stage %s: group "%s" is active already' % (n, g))
                on[w].add(g)
            for a in r.get('DACT_'+key) or []:
                g = a.get(name) if isinstance(a, dict) else a
                if g not in on[w]: err.append('Stage %s: group "%s" is taken away but was not active' % (n, g))
                on[w].discard(g)
        if not (r.get('DURATION') or 0) >= 0: err.append('Stage %s has a negative duration' % n)
    if M['STAG']:
        q = stage_supports(lambda t: M[t]); err += q[0]; warn += q[1]
        if set(E)-seen: err.append('Elements that no stage builds: '+some(sorted(set(E)-seen)))
        q = {x.get('GROUP_NAME') or '' for _, x in M.items('CONS')}-on['b']-{''}
        if q: warn.append('Support groups that no stage uses at the end: '+some(q))
        if any(not (x.get('GROUP_NAME') or '') for _, x in M.items('CONS')): warn.append('Supports without a boundary group are not in any stage.')
    q = mesh(M)
    if q['plates']: err += q['errors']; warn += q['warnings']; info['mesh'] = q.get('summary')
    ec = [i for i, e in M.good().items() if e.get('TYPE') == 'BEAM' and str(e.get('SECT')) in s and (s[str(e['SECT'])].get('SECT_BEFORE') or {}).get('OFFSET_PT') not in (None, 'CC')]
    if ec: info['beams_with_section_offset'] = len(ec)
    return {'ready_for_analysis': not err, 'errors': err, 'warnings': warn, 'model': info, 'not_checked': 'Size of stiffness values, material data against a code, tendon geometry, inner mechanisms of trusses, and whether the loads are the right ones.'}

# ------------------------------------------------------------------ loads
AX = {'GX': 0, 'GY': 1, 'GZ': 2}; LX = {'LX': 0, 'LY': 1, 'LZ': 2}
def loads(M, want=None):
    """{case: {'F': [..], 'M': [.. about the origin], 'left_out': [...]}} in the units of the model"""
    o = {}; X = M.X; E = M.good()
    def c(n): return o.setdefault(n, {'F': np.zeros(3), 'M': np.zeros(3), 'left_out': Counter(), 'kinds': Counter()})
    def add(n, F, p, Mo=(0, 0, 0)): q = c(n); q['F'] = q['F']+F; q['M'] = q['M']+np.cross(p, F)+np.array(Mo, float)
    for k, x in M.items('CNLD'):
        n = x.get('LCNAME')
        if k in X: add(n, np.array([float(x.get(a) or 0) for a in ('FX', 'FY', 'FZ')]), X[k], [float(x.get(a) or 0) for a in ('MX', 'MY', 'MZ')]); c(n)['kinds']['nodal'] += 1
    for k, x in M.items('BMLD'):
        n, T, D, d = x.get('LCNAME'), x.get('TYPE'), x.get('D') or [0]*4, x.get('DIRECTION'); P = x.get('P') or [0]*4
        if k not in E or T == 'PRESSURE' or d not in AX and d not in LX: c(n)['left_out']['beam load '+str(T)] += 1; continue
        a, b = M.points(E[k])[:2]; L = np.linalg.norm(b-a); ecc = ecj = np.zeros(3)
        if x.get('USE_ECCEN') and 'MOMENT' not in T:                                   # type 1 = from the offset point, which is the node line; type 0 = from the centroid, whose place is not worked out here
            u = x.get('ECCEN_DIR'); h1 = float(x.get('I_END') or 0); h2 = float(x.get('J_END') or 0) if x.get('USE_J_END') else h1
            if x.get('ECCEN_TYPE') == 1 and (u in AX or u in LX): u = np.eye(3)[AX[u]] if u in AX else beam_axes(a, b, float(E[k].get('ANGLE') or 0))[LX[u]]; ecc, ecj = h1*u, h2*u
            else: c(n)['left_out']['moment from load eccentricity'] += 1
        v = np.eye(3)[AX[d]] if d in AX else beam_axes(a, b, float(E[k].get('ANGLE') or 0))[LX[d]]; pts = []
        if T in ('UNILOAD', 'UNIMOMENT'):
            Lp = L*math.sqrt(max(0, 1-np.dot(unitv(b-a), v)**2)) if x.get('USE_PROJECTION') and d in AX else L
            for i in range(3):
                x1, x2, w1, w2 = D[i], D[i+1], P[i], P[i+1]
                if x2 <= x1: break
                q = (w1+w2)/2*(x2-x1)*Lp
                if q or w1 or w2: pts.append((q, x1+(x2-x1)*((w1+2*w2)/(3*(w1+w2)) if abs(w1+w2) > 1e-12 else .5)))
                if not q and w1: c(n)['left_out']['beam load that changes sign (moment part)'] += 1
        else: pts = [(P[i], D[i]) for i in range(4) if P[i]]
        for q, s in pts:
            p = a+(b-a)*s
            if 'MOMENT' in T: add(n, np.zeros(3), p, q*v)
            else: add(n, q*v, p+ecc*(1-s)+ecj*s)
        c(n)['kinds']['beam'] += 1
    for k, x in M.items('PRES'):
        n, d = x.get('LCNAME'), x.get('DIRECTION', 'NORMAL')
        if k not in E or x.get('ELEM_TYPE', 'PLATE') != 'PLATE': c(n)['left_out']['pressure on '+str(x.get('ELEM_TYPE'))] += 1; continue
        P = M.points(E[k]); ax = plate_axes(P)
        if x.get('FACE_EDGE_TYPE') == 'EDGE':
            j = int(x.get('EDGE_FACE') or 1)-1; w = x.get('EDGE_LOADS') or [0, 0, 0]
            if d == 'NORMAL' or j >= len(P): c(n)['left_out']['edge pressure normal to the edge'] += 1; continue
            a, b = P[j], P[(j+1) % len(P)]; w1, w2 = (w[0], w[0]) if w[0] else (w[1], w[2]); A = np.linalg.norm(b-a); q = (w1+w2)/2*A; p = a+(b-a)*((w1+2*w2)/(3*(w1+w2)) if w1+w2 else .5)
        else:
            w = (x.get('FORCES') or [0]*5)+[0]*5; f = [w[0]]*len(P) if w[0] else w[1:1+len(P)]; A = area(P); q = 0; p = np.zeros(3)
            T3 = [(0, 1, 2), (0, 2, 3)] if len(P) == 4 else [(0, 1, 2)]                       # linear over two triangles
            for t in T3:
                At = area([P[i] for i in t]); s = sum(f[i] for i in t); Q = At*s/3; q += Q; p = p+sum(P[i]*(f[i]+s) for i in t)*At/12
            p = p/q if q else sum(P)/len(P)
        v = np.eye(3)[AX[d]] if d in AX else ax[2] if d == 'NORMAL' else ax[LX[d]] if d in LX else unitv(np.array(x.get('VECTORS') or [0, 0, 0], float))
        if x.get('OPT_PROJECTION') and d in AX: q *= abs(np.dot(ax[2], v))
        add(n, q*v, p); c(n)['kinds']['pressure'] += 1
    B = list(M['BODF'].values())
    if B:
        g, p, miss = weight(M)
        for r in B:
            f = np.array([float(v) for v in r.get('FV') or [0, 0, 0]]); n = r.get('LCNAME')
            if g is not None: add(n, g*f, p)                                     # factor (0,0,-1) = weight downward
            if miss: c(n)['left_out']['self weight of '+miss] += 1
            c(n)['kinds']['self weight'] += 1
    for t in ('ETMP', 'STMP', 'GTMP', 'BTMP', 'NTMP', 'TDPL', 'SDSP'):
        for r in M[t].values():
            for x in r.get('ITEMS') or [r]: c(x.get('LCNAME'))['kinds']['no outer force ('+t+')'] += 1
    return {n: q for n, q in o.items() if not want or n in want}
def usersize(n, v):
    """Area of a steel section given by its sizes, without the fillets"""
    v = v+[0]*(8-len(v)); H, B, t, f = v[:4]
    if n == 'H': return B*f+(v[4] or B)*(v[5] or f)+(H-f-(v[5] or f))*t
    if n == 'P': return math.pi*(H-B)*B
    if n == 'B': c = v[5] or f; return B*(f+c)+2*t*(H-f-c)
    if n in ('T', 'L', '2L'): return (B*f+(H-f)*t)*(2 if n == '2L' else 1)
    if n in ('C', '2C'): return (B*f+(v[4] if n == 'C' and v[4] else B)*(v[5] if n == 'C' and v[5] else f)+(H-f-(v[5] if n == 'C' and v[5] else f))*t)*(2 if n == '2C' else 1)
    return None
def outlines(s):
    """Girder outlines [end I, end J] and slab [width, thickness, haunch] of a composite section with a concrete I-girder: top edge at 0, points (y, z) counter-clockwise"""
    b = s.get('SECT_BEFORE') or {}; L = [b.get('SECT_I') or {}]+([s['COMPOSITE_J']] if s.get('COMPOSITE_J') else []); o = []
    if b.get('SHAPE') not in ('CI', 'CPCI'): return None
    for x in L:
        A, B = x.get('vSIZE_PSC_A'), x.get('vSIZE_PSC_B')
        if not A or not B or A[3] or A[4] or A[7] or A[8]: return None
        z = [0, A[1], A[1]+A[2], A[1]+A[2]+A[5], A[1]+A[2]+A[5]+A[6], A[1]+A[2]+A[5]+A[6]+A[9]]; P = [(-B[1], 0), (-B[1], -z[1]), (-B[0], -z[2]), (-B[0], -z[3]), (-B[4], -z[4]), (-B[4], -z[5])]; o.append(P+[(-y, v) for y, v in reversed(P)])
    return o, ((s.get('SECT_AFTER') or {}).get('SLAB') or [0, 0, 0])[:3]          # the program gives back a fourth number (01-01-2027)
def weighed(s):
    """Area of a composite section that MIDAS weighs: girder + slab / density ratio; ratio 0 leaves the slab out"""
    b = s.get('SECT_BEFORE') or {}; r = float(b.get('MATL_DENS') or 0); v = (b.get('SECT_I') or {}).get('vSIZE') or []; f = lambda P: abs(sum(p[0]*q[1]-q[0]*p[1] for p, q in zip(P, P[1:]+P[:1])))/2
    if s.get('SECTTYPE') not in ('COMPOSITE', 'TAPERED'): return None
    q = outlines(s); a = s.get('SECT_AFTER') or {}
    if q: g = sum(f(P) for P in q[0])/len(q[0]); S = q[1]
    elif b.get('SHAPE') == 'I' and len(v) >= 6: g = v[0]*v[1]+v[2]*v[3]+v[4]*v[5]; S = a.get('SLAB') or [0, 0, 0]
    elif b.get('SHAPE') == 'PC' and (b.get('SECT_I') or {}).get('OUTER_POLYGON'):
        h = lambda k: sum(f([(p['X'], p['Y']) for p in x['VERTEX']]) for x in b['SECT_I'].get(k) or []); g = h('OUTER_POLYGON')-h('INNER_POLYGON'); S = (a.get('SECT_J') or {}).get('vSIZE') or [0, 0, 0]
    else: return None
    return g+(S[0]*S[1]/r if r else 0)
def areas(M):
    """{section number: area} from MIDAS (OPE/SECTPROP) in the unit of the model"""
    u = str(next(iter(M['UNIT'].values()), {}).get('DIST', 'M')).upper(); o = {}
    try: d = M.m.call('GET', '/ope/SECTPROP').get('SECTPROP') or {}
    except (MidasError, AttributeError): d = {}
    k = {'M': 1, 'CM': .01, 'MM': .001, 'FT': .3048, 'IN': .0254}
    for i, t in d.items():
        for r in t.get('DATA') or []:
            if str(r[0]).lower() == 'area':
                g = re.match(r'([a-z]+)', str(r[2]).lower()); f = k.get(g[1].upper()) if g else None
                if f: o[i] = float(r[1])*f**2/k[u]**2
    for i, s in M['SECT'].items():
        b = s.get('SECT_BEFORE') or {}; v = (b.get('SECT_I') or {}).get('vSIZE') or []
        if i not in o and s.get('SECTTYPE') == 'DBUSER' and b.get('SHAPE') in ('SB', 'SR') and v: o[i] = v[0]*v[1] if b['SHAPE'] == 'SB' else math.pi*v[0]**2/4
        if i not in o and s.get('SECTTYPE') == 'DBUSER' and b.get('DATATYPE') == 2 and v: a = usersize(b.get('SHAPE'), [float(x or 0) for x in v]); o.update({i: a} if a else {})
        q = b.get('SECT_I') or {}; c = weighed(s)
        if c: o[i] = c
        if i not in o and s.get('SECTTYPE') == 'PSC' and q.get('OUTER_POLYGON'):
            a = lambda R: abs(sum(p['X']*r['Y']-r['X']*p['Y'] for p, r in zip(R, R[1:]+R[:1])))/2; o[i] = sum(a(x['VERTEX']) for x in q['OUTER_POLYGON'])-sum(a(x['VERTEX']) for x in q.get('INNER_POLYGON') or [])
    return o
def volumes(M):
    """[(element, volume or None, centre)]"""
    A = areas(M); o = []
    for i, e in M.good().items():
        P = M.points(e); t = e.get('TYPE'); c = sum(P)/len(P)
        if t in LINE and str(e.get('SECT')) in A: o.append((i, A[str(e['SECT'])]*np.linalg.norm(P[1]-P[0]), c))
        elif t in PLANE and str(e.get('SECT')) in M['THIK'] and M['THIK'][str(e['SECT'])].get('TYPE') == 'VALUE': o.append((i, float(M['THIK'][str(e['SECT'])].get('T_IN') or 0)*area(P), c))
        elif t == 'SOLID' and len(P) in (4, 6, 8): o.append((i, solid(P), c))
        else: o.append((i, None, c))
    return o
def solid(P):
    """Volume of a solid with 4, 6 or 8 corners"""
    v = lambda a, b, c, d: abs(np.dot(P[b]-P[a], np.cross(P[c]-P[a], P[d]-P[a])))/6
    return float(sum(v(*q) for q in {4: [(0, 1, 2, 3)], 6: [(0, 1, 2, 3), (1, 2, 3, 4), (2, 3, 4, 5)], 8: [(0, 1, 3, 4), (1, 2, 3, 6), (1, 4, 5, 6), (3, 4, 6, 7), (1, 3, 4, 6)]}[len(P)]))
def weight(M):
    d = {k: next((float(p['DEN']) for p in r.get('PARAM') or [] if p.get('P_TYPE') == 2 and p.get('DEN') is not None), None) for k, r in M['MATL'].items()}; g, p, miss = 0, np.zeros(3), Counter()
    for i, v, c in volumes(M):
        w = d.get(str(M.E[i].get('MATL')))
        if v is None or w is None: miss['section area not known' if v is None else 'weight of a standard material not known'] += 1; continue
        g += v*w; p = p+c*v*w
    return (g if g else None), (p/g if g else p), ', '.join('%d elements (%s)' % (n, k) for k, n in miss.items())

def hinged(M):
    """{supported node: (level where its force meets the structure, link)}. A MIDAS elastic link without a place for its shear spring (bSHEAR false) passes the shear on, but not the moment shear x length of the link."""
    n = Counter(int(x) for r in M['ELNK'].values() for x in r['NODE'][:2]); busy = {x for e in M.good().values() for x in M.nodes(e)} | {k for k, _ in M.items('RIGD')} | {int(s) for _, r in M.items('RIGD') for s in r.get('S_NODE') or []}; o = {}
    for r in M['ELNK'].values():
        a, b = (int(x) for x in r['NODE'][:2])
        for low, top in ((a, b), (b, a)):
            if not r.get('bSHEAR') and r.get('LINK') == 'GEN' and n[low] == 1 and low not in busy and low in M.X and top in M.X: o[low] = M.X[top]
    return o
def balance(M, R, L, tol=.01):
    """Applied loads against reactions, static case by static case; R in kN, m, model in kN, m"""
    o = []; H = hinged(M)
    for n, q in R.items():
        F = sum((np.array(v[:3]) for v in q.values()), np.zeros(3)); Mo = sum((np.cross(H.get(k, M.X[k]), v[:3])+v[3:] for k, v in q.items() if k in M.X), np.zeros(3)); lost = np.linalg.norm(sum((np.cross(H[k]-M.X[k], v[:3]) for k, v in q.items() if k in H), np.zeros(3))); a = L.get(n)
        if a is None: o.append({'case': n, 'result': 'no loads found in the model for this case', 'reactions': r3(F)}); continue
        s = max(np.linalg.norm(a['F']), np.linalg.norm(F), 1e-9); d = np.linalg.norm(a['F']+F)/s if max(np.linalg.norm(a['F']), np.linalg.norm(F)) > 1e-3 else 0; full = not a['left_out']
        lever = max(M.size(), 1); dm = np.linalg.norm(a['M']+Mo)/(s*lever) if d or s > 1e-3 else 0
        o.append({'case': n, 'applied_FX_FY_FZ': r3(a['F']), 'reactions_FX_FY_FZ': r3(F), 'difference_percent': round(100*d, 3), 'moment_difference_percent': round(100*dm, 3), 'result': 'in balance' if d < tol and dm < tol else 'NOT IN BALANCE' if full else 'not complete: some loads could not be added up', **({'left_out': dict(a['left_out'])} if not full else {}), **({'moment_not_passed_by_bearing_links': round(float(lost), 3), 'note': 'The elastic links pass the shear but not shear x link length (no place given for the shear spring). The vertical reactions of this case miss that small moment.'} if lost > .001*s*lever else {})})
    return o
r3 = lambda v: [round(float(x), 4)+0.0 for x in v]
def qa(M, cases, kinds):
    """Do the results have every case and every number, are they finite, and are static cases in balance?"""
    o = {'tables': {}, 'errors': [], 'warnings': []}; names = {results.plain(results.base(c)[0]) for c in cases}; E = M.good(); want = {'REACTIONG': {k for k, r in M.items('CONS') if any(flags(r.get('CONSTRAINT')))}, 'DISPLACEMENTG': {n for e in E.values() for n in M.nodes(e)}, 'BEAMFORCE': {i for i, e in E.items() if e.get('TYPE') == 'BEAM'}, 'PLATEFORCEUL': {i for i, e in E.items() if e.get('TYPE') == 'PLATE'}}
    for k in kinds:
        if not want.get(k): continue
        try: H, D = results.table(M.m, k, cases, **({'NODE_FLAG': {'CENTER': True, 'NODES': True}} if k.startswith('PLATE') else {}))
        except MidasError as e: o['errors'].append('%s: %s' % (k, e)); continue
        i = H.index('Elem') if 'Elem' in H and k not in ('REACTIONG', 'DISPLACEMENTG') else H.index('Node'); l = H.index('Load'); got = defaultdict(set); bad = 0; big = 0
        val = [c for c, h in enumerate(H) if h not in results.KEYS]
        for r in D:
            n = results.num(r[i])
            if n is None: continue
            b = results.base(r[l]); got[b[0]+(':'+b[2] if b[2] else '')].add(int(n)); v = [results.num(r[c]) for c in val]; bad += any(x is None and str(r[c]).strip() not in ('', '-') for x, c in zip(v, val)); big = max([big]+[abs(x) for x in v[:3] if x is not None])
        o['tables'][k] = {'rows': len(D), 'cases': len({c.rsplit(':', 1)[0] if c.endswith((':max', ':min')) else c for c in got})}
        nam = {c: results.plain(c.rsplit(':', 1)[0] if c.endswith((':max', ':min')) else c) for c in got}; miss = names-set(nam.values())
        if miss: o['errors'].append('%s: no rows for %s' % (k, some(sorted(miss))))
        for c, s in got.items():
            if nam[c] in names and want[k]-s: o['errors'].append('%s, %s: %d %s missing: %s' % (k, c, len(want[k]-s), 'nodes' if i == H.index('Node') and 'Elem' not in H else 'numbers', some(sorted(want[k]-s))))
        if bad: o['errors'].append('%s: %d rows with values that are not numbers' % (k, bad))
        if k == 'DISPLACEMENTG' and big > M.size()/50: o['errors'].append('Largest displacement %.4g m is more than 1/50 of the model size: the structure is probably unstable' % big)
    st = [c for c in cases if c.endswith('(ST)')]
    if st:
        u = next(iter(M['UNIT'].values()), {})
        if (str(u.get('FORCE')).upper(), str(u.get('DIST')).upper()) != ('KN', 'M'): o['warnings'].append('Balance was not checked: the model is not in kN and m.')
        else:
            try: o['balance'] = balance(M, results.reactions(M.m, st), loads(M)); o['errors'] += ['%s: loads and reactions are not in balance (%s %%)' % (b['case'], b.get('difference_percent')) for b in o['balance'] if b['result'] == 'NOT IN BALANCE']; o['warnings'] += ['%s: %s' % (b['case'], b['result']) for b in o['balance'] if b['result'].startswith('no')]
            except MidasError as e: o['errors'].append('Reactions: %s' % e)
    else: o['warnings'].append('No static case was given, so no balance was checked. Envelopes and moving loads have no balance.')
    return o

# ------------------------------------------------------------------ .mct file without MIDAS
def inventory(path):
    """What is inside an .mct file, and plain mistakes in it. Civil NX is not needed."""
    import mct_tools, store
    t = open(path, encoding='cp1252', errors='replace').read(); B = mct_tools.blocks(t); err = []; f = lambda l: [x.strip() for x in l.split(',')]
    for k in ('*UNIT', '*NODE', '*ELEMENT'):
        if not B.get(k): err.append('Missing or empty '+k)
    if '*ENDDATA' not in B: err.append('No *ENDDATA: the file may be cut off')
    N = [f(l) for l in B.get('*NODE', [])]; E = [f(l) for l in B.get('*ELEMENT', [])]
    for n, L in (('node', N), ('element', E)):
        d = [k for k, c in Counter(r[0] for r in L).items() if c > 1]
        if d: err.append('Double %s numbers: %s' % (n, some(d)))
    ids = {r[0] for r in N}; T = Counter(r[1].upper() for r in E if len(r) > 1); M, S, K = ({f(l)[0] for l in B.get(k, [])} for k in ('*MATERIAL', '*SECTION', '*THICKNESS')); TK = {'NODE': {}, 'ELEM': {}}
    try: TK['NODE'] = {r[0]: {'X': float(r[1]), 'Y': float(r[2]), 'Z': float(r[3])} for r in N}
    except (ValueError, IndexError): err.append('A node line is not readable')
    for r in E:
        if len(r) < 6: err.append('Element line too short: '+r[0]); continue
        t2 = r[1].upper(); n = [x for x in (r[4:6] if t2 in LINE else r[4:8]) if x not in ('', '0')]; TK['ELEM'][r[0]] = {'TYPE': t2, 'MATL': r[2], 'SECT': r[3], 'NODE': [int(x) for x in n if x.isdigit()]}
        if set(n)-ids or len(set(n)) != len(n): err.append('Element %s: nodes missing or used twice' % r[0])
        if M and r[2] not in M: err.append('Element %s: material %s missing' % (r[0], r[2]))
        if t2 in LINE and S and r[3] not in S or t2 in PLANE and r[3] not in K: err.append('Element %s: section or thickness %s missing' % (r[0], r[3]))
    o = {'file': path, 'sha256': store.sha(path), 'unit': B.get('*UNIT', [''])[:1], 'nodes': len(N), 'elements': dict(T), 'materials': len(M), 'static_cases': [f(l)[0] for l in B.get('*STLDCASE', [])], 'stages': sum(l.upper().startswith('NAME=') for l in B.get('*STAGE', [])), 'tendons': sum(l.upper().startswith('NAME=') for l in B.get('*TDN-PROFILE', [])), 'moving_load_cases': [k for k in B if k.startswith(('*MVLD', '*MOVE'))], 'combinations': sum(l.upper().startswith('NAME=') for l in B.get('*LOADCOMB', [])), 'commands': sorted(B)}
    if T.keys() & set(PLANE) and TK['NODE']: q = mesh(Model(None, TK)); o['mesh'] = q.get('summary'); err += q['errors']; o['warnings'] = q['warnings']
    err += mct_tools.mistakes(t)
    return dict(o, errors=err[:60], good=not err, note='Reads the text only. It does not replace the import, the preflight or the analysis.')
