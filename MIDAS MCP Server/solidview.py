"""Real shape of beam elements for the 3D picture: outlines of the sections, moved to their offset point and stretched along the member. Only for looking; nothing is calculated with it."""
import math
import numpy as np
import checks
def circle(d, n=20): return [(d/2*math.cos(2*math.pi*i/n), d/2*math.sin(2*math.pi*i/n)) for i in range(n)]
def rect(w, h, top=0.0, y=0.0): return [(y-w/2, top-h), (y+w/2, top-h), (y+w/2, top), (y-w/2, top)]
def steel(B, f, t, hw, b2, f2, top=0.0):
    H = f+hw+f2; return [(-b2/2, top-H), (b2/2, top-H), (b2/2, top-H+f2), (t/2, top-H+f2), (t/2, top-f), (B/2, top-f), (B/2, top), (-B/2, top), (-B/2, top-f), (-t/2, top-f), (-t/2, top-H+f2), (-b2/2, top-H+f2)]
def sized(shape, v):
    v = [float(x) for x in v]+[0]*8
    if shape in ('SB', 'B') and v[1]: return [rect(v[1], v[0])]
    if shape in ('SR', 'P'): return [circle(v[0])]
    if shape == 'H': return [steel(v[1], v[3], v[2], v[0]-v[3]-(v[5] or v[3]), v[4] or v[1], v[5] or v[3])]
    if shape == 'T': H, B, t, f = v[:4]; return [[(-t/2, -H), (t/2, -H), (t/2, -f), (B/2, -f), (B/2, 0), (-B/2, 0), (-B/2, -f), (-t/2, -f)]]
    if shape == 'L': H, B, t, f = v[:4]; return [[(-B/2, -H), (-B/2+t, -H), (-B/2+t, -f), (B/2, -f), (B/2, 0), (-B/2, 0)]]
    if shape == 'C': H, B, t, f = v[:4]; return [[(-B/2, -H), (B/2, -H), (B/2, -H+f), (-B/2+t, -H+f), (-B/2+t, -f), (B/2, -f), (B/2, 0), (-B/2, 0)]]
def value(r): return [[(float(p['X']), float(p['Y'])) for p in q['VERTEX']] for q in r.get('OUTER_POLYGON') or []]
def rings(s):
    """[(outline at I, outline at J)] before the offset, or None when the shape is not known here"""
    b = s.get('SECT_BEFORE') or {}; I = b.get('SECT_I') or {}; q = checks.outlines(s); slab = (s.get('SECT_AFTER') or {}).get('SLAB') or [0, 0, 0]
    if q:
        w, t, h = q[1]; E = [[(y, z-t-h) for y, z in P] for P in q[0]]; o = [(E[0], E[-1])]
        if w and t: o.append((rect(w, t), rect(w, t)))
        return o
    if s.get('SECTTYPE') == 'COMPOSITE' and b.get('SHAPE') == 'I' and len(I.get('vSIZE') or []) >= 6: v = [float(x) for x in I['vSIZE']]; w, t, h = slab; P = steel(v[2], v[3], v[1], v[0], v[4], v[5], -t-h); return [(P, P), (rect(w, t), rect(w, t))]
    J = b.get('SECT_J') or I; A, B = (value(r) or sized(b.get('SHAPE'), r['vSIZE']) if r.get('vSIZE') else value(r) for r in (I, J))
    if not A or not B or len(A) != len(B) or any(len(x) != len(y) for x, y in zip(A, B)): return None
    return list(zip(A, B))
def moved(s, R):
    """Outlines with the node at (0, 0)"""
    b = s.get('SECT_BEFORE') or {}; pt = b.get('OFFSET_PT') or 'CC'; o = []
    for k in (0, 1):
        P = [p for r in R for p in r[k]]; y0, y1, z0, z1 = min(p[0] for p in P), max(p[0] for p in P), min(p[1] for p in P), max(p[1] for p in P)
        S = [(r[k], sum(p[0]*q[1]-q[0]*p[1] for p, q in zip(r[k], r[k][1:]+r[k][:1]))/2) for r in R]; mid = sum(sum((p[1]+q[1])*(p[0]*q[1]-q[0]*p[1]) for p, q in zip(r, r[1:]+r[:1]))/6*(1 if a > 0 else -1) for r, a in S)/max(sum(abs(a) for _, a in S), 1e-12)
        y = {'L': y1, 'R': y0}.get(pt[0], (y0+y1)/2); z = {'T': z1, 'B': z0}.get(pt[1:2], mid)
        if b.get('VERT_OFFSET_OPT') == 1: z -= float(b.get('USERDEF_OFFSET_ZI') or 0)
        o.append([[(a-y, c-z) for a, c in r[k]] for r in R])
    return o
def axes(d, angle):
    """Local y and z of a beam: z looks up; for an upright member z looks along global X"""
    x = d/np.linalg.norm(d); up = np.array([1.0, 0, 0]) if math.hypot(x[0], x[1]) < 1e-6 else np.array([0, 0, 1.0]); y = np.cross(up, x); y /= np.linalg.norm(y); z = np.cross(x, y); a = math.radians(angle); return y*math.cos(a)+z*math.sin(a), z*math.cos(a)-y*math.sin(a)
def solids(M, S):
    """Turns the lines of a scene into bodies where the shape is known. Tapered groups are stretched over all their elements."""
    names = M['SECT']; ready = {}; part = {}; X = S['X']; at = {n: i for i, n in enumerate(S['ids'])}; keep = []; kinds = {n: i for i, (n, _) in enumerate(S['K'])}; COL = [c for _, c in S['K']]
    for r in M['TSGR'].values():
        L = [int(e) for e in r.get('ELEMLIST') or []]; d = [float(np.linalg.norm(np.subtract(*[M.X[n] for n in M.nodes(M.E[e])[:2]]))) for e in L if e in M.E]; T = sum(d); a = 0
        for e, w in zip(L, d): part[e] = (a/T, (a+w)/T); a += w
    for l in S['L']:
        e = M.E.get(l[0]); s = names.get(str(e.get('SECT'))) if e else None; k = str(e.get('SECT')) if e else None
        if s is None: keep.append(l); continue
        if k not in ready: R = rings(s); ready[k] = moved(s, R) if R else None
        if ready[k] is None: keep.append(l); continue
        P, Q = np.array(X[l[2]], float), np.array(X[l[3]], float); y, z = axes(Q-P, float(e.get('ANGLE') or 0)); f0, f1 = part.get(l[0], (0, 1))
        for i, (u, v) in enumerate(zip(*ready[k])):
            u, v = np.array(u), np.array(v); a, b = u+(v-u)*f0, u+(v-u)*f1; n = len(u); base = len(X); X += [[round(float(c), 4) for c in P+p[0]*y+p[1]*z] for p in a]+[[round(float(c), 4) for c in Q+p[0]*y+p[1]*z] for p in b]; F = [tuple(range(base, base+n)), tuple(range(base+n, base+2*n))]+[(base+j, base+(j+1) % n, base+n+(j+1) % n, base+n+j) for j in range(n)]; c = l[1]
            if i and len(ready[k][0]) > 1:                                             # the slab of a composite section gets its own colour and can be switched off
                if 'Slab of composite sections' not in kinds: kinds['Slab of composite sections'] = len(S['K']); S['K'].append(['Slab of composite sections', '#9aa7b5'])
                c = kinds['Slab of composite sections']
            S['F'] += [(l[0], c, f) for f in F]
    S['L'] = keep; S['solid'] = True; return S
