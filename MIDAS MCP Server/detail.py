"""Finding, changing and showing parts of a model: selection by place, bending a straight model onto a curve, beams into plates, and a 3D picture that needs no MIDAS window.
The ideas (selection by line, box and polygon, model on a new alignment, line to plate, preview in the browser) come from the MIT library midas_civil of MIDASIT; the code here is new."""
import html, json, math
from typing import Annotated, Literal, Optional, Union
import numpy as np
from pydantic import Field
import bridge as b, checks
from core import Strict
from midas_client import MidasError
XYZ = Annotated[list[float], Field(min_length=3, max_length=3)]
# ------------------------------------------------------------------ find
class InBox(Strict): kind: Literal['box']; low: XYZ; high: XYZ
class OnLine(Strict): kind: Literal['line']; first: XYZ; last: XYZ
class OnPlane(Strict): kind: Literal['plane']; axis: Literal['X', 'Y', 'Z']; value: float
class InBall(Strict): kind: Literal['ball']; centre: XYZ; radius: Annotated[float, Field(gt=0)]
class InPolygon(Strict): kind: Literal['polygon']; corners: Annotated[list[XYZ], Field(min_length=3, max_length=60, description='Corners of a flat area in order')]
Place = Annotated[Union[InBox, OnLine, OnPlane, InBall, InPolygon], Field(discriminator='kind')]
def within(X, q, tol):
    """True for each point of X that lies in the place"""
    if q.kind == 'box': a, c = np.array([q.low, q.high], float); return ((X >= np.minimum(a, c)-tol) & (X <= np.maximum(a, c)+tol)).all(1)
    if q.kind == 'plane': return np.abs(X[:, 'XYZ'.index(q.axis)]-q.value) <= tol
    if q.kind == 'ball': return np.linalg.norm(X-np.array(q.centre), axis=1) <= q.radius+tol
    if q.kind == 'line':
        a, c = np.array(q.first, float), np.array(q.last, float); d = c-a; L = np.linalg.norm(d)
        if L < 1e-9: raise MidasError('The line has no length.')
        t = np.clip((X-a)@d/L**2, 0, 1); return np.linalg.norm(X-a-t[:, None]*d, axis=1) <= tol
    P = np.array(q.corners, float); o = P.mean(0); n = np.sum([np.cross(P[i]-o, P[(i+1) % len(P)]-o) for i in range(len(P))], 0); A = np.linalg.norm(n)
    if A < 1e-9: raise MidasError('The polygon has no area.')
    n /= A
    if np.abs((P-o)@n).max() > max(tol, 1e-3*math.sqrt(A)): raise MidasError('The corners do not lie in one plane.')
    e = P[1]-P[0]; e = e/np.linalg.norm(e); f = np.cross(n, e); U, V = (X-o)@e, (X-o)@f; Q = np.column_stack([(P-o)@e, (P-o)@f]); r = np.zeros(len(X), bool); near = np.zeros(len(X), bool)
    for (x1, y1), (x2, y2) in zip(Q, np.roll(Q, -1, 0)):
        c = (y1 > V) != (y2 > V); r ^= c & (U < np.where(c, (x2-x1)*(V-y1)/np.where(y2 == y1, 1, y2-y1)+x1, 0)); d = np.array([x2-x1, y2-y1]); L = d@d; t = np.clip(((U-x1)*d[0]+(V-y1)*d[1])/max(L, 1e-18), 0, 1); near |= np.hypot(U-x1-t*d[0], V-y1-t*d[1]) <= tol
    return (np.abs((X-o)@n) <= tol) & (r | near)
def pick(M, places, tol, whole, types, material, section, groups):
    """Node and element numbers that fit all conditions"""
    I = np.array(sorted(M.X)); X = np.array([M.X[i] for i in I]) if len(I) else np.zeros((0, 3)); ok = np.ones(len(I), bool)
    for q in places: ok &= within(X, q, tol)
    N = set(I[ok].tolist()); E = []; num = lambda v, t, k: None if v is None else b.lookup(type('P', (), {'now': staticmethod(lambda t: M[t])}), t, k, v); m = num(material, 'MATL', 'NAME'); s = num(section, 'SECT', 'SECT_NAME'); G = None
    if groups:
        G = (set(), set()); R = {r.get('NAME'): r for r in M['GRUP'].values()}
        for g in groups:
            if g not in R: raise MidasError('Structure group "%s" is not in the model.' % g)
            G[0].update(map(int, R[g].get('N_LIST') or [])); G[1].update(map(int, R[g].get('E_LIST') or []))
        N &= G[0]
    for i, e in M.good().items():
        n = M.nodes(e)
        if (all if whole else any)(x in N or (G and i in G[1] and not places) for x in n) and (not types or e.get('TYPE') in types) and (m is None or e.get('MATL') == m) and (s is None or (e.get('SECT') == s and e.get('TYPE') in ('BEAM', 'TRUSS', 'TENSTR', 'COMPTR'))) and (not G or i in G[1]): E.append(i)
    if types or m is not None or s is not None: N &= {n for i in E for n in M.nodes(M.E[i])}
    return sorted(N), sorted(E)

# ------------------------------------------------------------------ bend
def bend(p, start, direction, a):
    """Moves all nodes from a straight axis to a new alignment. Distances from the axis stay the same."""
    p.unit(); L = b.Line(a); t = math.radians(direction); d = np.array([math.cos(t), math.sin(t)]); o = np.array(start, float); turn = {}; X = {}; far = [0., 0.]; big = 0
    for i, r in p.have('NODE').items():
        q = np.array([float(r.get(c) or 0) for c in 'XYZ'])-o; s = float(q[:2]@d); y = float(q[1]*d[0]-q[0]*d[1]); x = L.point(s, y, q[2]); X[int(i)] = np.array(x); turn[int(i)] = L.heading(s)-direction; far = [min(far[0], s), max(far[1], s)]; big = max(big, abs(y)); p.change('NODE', i, dict(r, **b.xyz(x)))
    if not X: raise MidasError('The model has no nodes.')
    R = [q.radius for q in a.parts if q.kind == 'arc']
    if R and min(R) <= big: raise MidasError('Nodes lie %.2f m beside the axis, more than the radius %.2f m.' % (big, min(R)))
    if far[0] < -1e-6 or far[1] > L.L+1e-6: p.warn.append('The model reaches from %.2f to %.2f m; the alignment is %.2f m long. Beyond its ends it goes straight on.' % (far[0], far[1], L.L))
    old = {int(i): np.array([float(r.get(c) or 0) for c in 'XYZ']) for i, r in p.have('NODE').items()}; up = lambda n: (lambda v: int(np.sign(v[2])) if np.hypot(*v[:2]) < 1e-6*max(abs(v[2]), 1e-9) else 0)(old[n[1]]-old[n[0]]); k = 0
    for t0, types in (('ELEM', ('BEAM', 'TRUSS', 'TENSTR', 'COMPTR')), ('ELNK', None)):
        for i, r in p.have(t0).items():
            n = [int(x) for x in r.get('NODE') or [] if x]
            if types and r.get('TYPE') not in types or len(n) < 2 or n[0] not in old or n[1] not in old: continue
            z = up(n)
            if z and abs(turn[n[0]]) > 1e-9: p.change(t0, i, dict(r, ANGLE=round(float(r.get('ANGLE') or 0)+z*turn[n[0]], 6))); k += 1
    p.info.update(nodes_moved=len(X), upright_members_and_links_turned=k, largest_turn_degrees=round(max(map(abs, turn.values())), 4))
    c = [i for i, r in p.have('CONS').items() if any(x['CONSTRAINT'][0] != x['CONSTRAINT'][1] or x['CONSTRAINT'][3] != x['CONSTRAINT'][4] for x in r.get('ITEMS') or []) and abs(turn.get(int(i), 0)) > .01]
    if c and not p.have('SKEW'): p.warn.append('Supports that hold only one direction stay in global X and Y: nodes %s. Give them node local axes (table SKEW).' % checks.some(c))
    if p.have('SKEW'): p.warn.append('Node local axes (SKEW) were not turned. Check each of them.')
    w = {x.get('LCNAME') for r in p.have('BMLD').values() for x in r.get('ITEMS') or [] if x.get('DIRECTION') in ('GX', 'GY')} | {x.get('LCNAME') for r in p.have('CNLD').values() for x in r.get('ITEMS') or [] if x.get('FX') or x.get('FY')}
    if w: p.warn.append('Loads in global X or Y keep their direction: %s.' % ', '.join(sorted(map(str, w))))
    if p.have('TDNA'): p.warn.append('Tendon profiles were not changed. Check in MIDAS that they still lie in the girders.')
    p.notes.append('Works on straight models along one axis. The element lengths beside the axis change on a curve.')

# ------------------------------------------------------------------ line to plate
def walls(sh, v):
    """Middle lines of the plates of a steel section: corner points [y, z] from the middle of the depth, and walls (point, point, thickness, part)"""
    v = list(v)+[0]*10
    if sh == 'H':
        H, B1, tw, t1, B2, t2 = v[:6]; B2, t2 = B2 or B1, t2 or t1; a, c = H/2-t1/2, -H/2+t2/2; return [(-B1/2, a), (0, a), (B1/2, a), (-B2/2, c), (0, c), (B2/2, c)], [(0, 1, t1, 'top flange'), (1, 2, t1, 'top flange'), (3, 4, t2, 'bottom flange'), (4, 5, t2, 'bottom flange'), (4, 1, tw, 'web')], H
    if sh == 'B':
        H, B, tw, t1, C, t2 = v[:6]; t2 = t2 or t1; w = (C or B-tw)/2; a, c = H/2-t1/2, -H/2+t2/2; P = [(-w, c), (w, c), (w, a), (-w, a)]; W = [(0, 1, t2, 'bottom flange'), (3, 2, t1, 'top flange'), (0, 3, tw, 'web'), (1, 2, tw, 'web')]
        if B/2-w > tw/2+1e-6: P += [(-B/2, a), (B/2, a), (-B/2, c), (B/2, c)]; W += [(4, 3, t1, 'top flange'), (2, 5, t1, 'top flange'), (6, 0, t2, 'bottom flange'), (1, 7, t2, 'bottom flange')]
        return P, W, H
    if sh == 'P':
        D, t = v[:2]; r = (D-t)/2; n = 16; return [(r*math.cos(2*math.pi*i/n), r*math.sin(2*math.pi*i/n)) for i in range(n)], [(i, (i+1) % n, t, 'wall') for i in range(n)], D
    raise MidasError('Only steel I (H), box (B) and pipe (P) sections with own sizes can be turned into plates; this one is "%s".' % sh)
def to_plates(p, elements, size, name, stiff_ends):
    p.unit(); E = p.have('ELEM'); N = p.have('NODE'); Q = [E.get(str(i)) for i in elements]
    if any(q is None for q in Q): raise MidasError('Not all of these elements are in the model.')
    if len({(q.get('MATL'), q.get('SECT')) for q in Q}) > 1 or any(q.get('TYPE') not in ('BEAM', 'TRUSS') for q in Q): raise MidasError('All elements must be beams with the same material and section.')
    s = p.have('SECT')[str(Q[0]['SECT'])]; f = s.get('SECT_BEFORE') or {}
    if s.get('SECTTYPE') != 'DBUSER' or f.get('DATATYPE') == 1: raise MidasError('The section must be a steel section with own sizes.')
    P, W, H = walls(f.get('SHAPE'), f['SECT_I']['vSIZE']); up = {'T': -H/2, 'B': H/2}.get(str(f.get('OFFSET_PT', 'CC'))[-1], None); ends = {}
    for q in Q: a, c = q['NODE'][:2]; ends.setdefault(a, []).append(c); ends.setdefault(c, []).append(a)
    tips = sorted(k for k, v in ends.items() if len(v) == 1)
    if len(tips) != 2 or any(len(v) > 2 for v in ends.values()): raise MidasError('The elements must form one line without branches.')
    chain = [Q[0]['NODE'][0] if Q[0]['NODE'][0] in tips else tips[0]]; back = None
    while len(chain) < len(ends): n = next(x for x in ends[chain[-1]] if x != back); back = chain[-1]; chain.append(n)
    X = [np.array([float(N[str(n)].get(c) or 0) for c in 'XYZ']) for n in chain]; x = checks.unitv(X[-1]-X[0]); L = float(np.linalg.norm(X[-1]-X[0]))
    if any(np.linalg.norm(np.cross(v-X[0], x)) > 1e-4*L for v in X): raise MidasError('The elements do not lie on a straight line. Take one straight part.')
    T = checks.beam_axes(X[0], X[-1], float(Q[0].get('ANGLE') or 0)); T = T if Q[0]['NODE'][0] == chain[0] or abs(T[0][2]) < 1-1e-6 else checks.beam_axes(X[-1], X[0], float(Q[0].get('ANGLE') or 0)); ey, ez = T[1], T[2]
    if up is None:                                                          # node line at the centroid
        ar = sum(math.hypot(P[j][0]-P[i][0], P[j][1]-P[i][1])*t for i, j, t, _ in W); up = -sum(math.hypot(P[j][0]-P[i][0], P[j][1]-P[i][1])*t*(P[i][1]+P[j][1])/2 for i, j, t, _ in W)/ar
    cuts = [0.]+[float(np.linalg.norm(v-X[0])) for v in X[1:]]; S = [0.]
    for a, c in zip(cuts, cuts[1:]): k = max(1, math.ceil((c-a)/size-1e-9)); S += [a+(c-a)*(i+1)/k for i in range(k)]
    B = b.Build(p); nm = name+' '; m = Q[0]['MATL']; row = {}; at = lambda y, z, s0: X[0]+x*s0+ey*y+ez*(z+up)
    def node(y, z, i):
        k = round(y, 6), round(z, 6), i
        if k not in row: row[k] = B.node(at(y, z, S[i]))
        return row[k]
    n = len(W)*(len(S)-1)*8
    if n > 40000: raise MidasError('The mesh would be too large. Use a larger size.')
    for i, j, t, part in W:
        (y1, z1), (y2, z2) = P[i], P[j]; k = max(1, math.ceil(math.hypot(y2-y1, z2-z1)/size-1e-9)); th = b.thick(p, t); L2 = [(y1+(y2-y1)*u/k, z1+(z2-z1)*u/k) for u in range(k+1)]
        for a in range(len(S)-1):
            for u in range(k): B.plate([node(*L2[u], a), node(*L2[u], a+1), node(*L2[u+1], a+1), node(*L2[u+1], a)], m, th, nm+part)
    if stiff_ends:
        p.group('BNGR', nm+'Ends')
        for e, i in ((chain[0], 0), (chain[-1], len(S)-1)):
            sl = [v for (y, z, a), v in row.items() if a == i]; p.item('RIGD', e, {'GROUP_NAME': nm+'Ends', 'DOF': 111111, 'S_NODE': sl})
    B.done(); w = sum(math.hypot(P[j][0]-P[i][0], P[j][1]-P[i][1])*t for i, j, t, _ in W); p.info.update(plates=len(p.new['ELEM']), length_m=round(L, 4), area_of_the_plates_m2=round(w, 6), old_elements=' '.join(map(str, sorted(elements))))
    p.warn.append('The old beam elements are still there, so stiffness and weight are double. After writing delete them: midas_db_delete ELEM %s.' % ' '.join(map(str, sorted(elements))))
    mid = [n for n in chain[1:-1] if any(n in (q.get('NODE') or []) for i, q in E.items() if int(i) not in elements)]
    if mid: p.warn.append('Other elements meet the line at nodes %s; join them to the plates by hand.' % checks.some(mid))
    if any(str(i) in p.have('BMLD') for i in elements): p.warn.append('The beam loads of these elements do not go over to the plates.')
    p.notes.append('Plates lie in the middle of their thickness; corners overlap a little. Stiffeners, welds and bolts are not in it.')

# ------------------------------------------------------------------ viewer
FACES = {8: [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], 6: [(0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)], 4: [(0, 1, 2), (0, 1, 3), (1, 2, 3), (2, 0, 3)]}
COL = ['#2a78d6', '#e07b39', '#1f9d8a', '#c0392b', '#8e6bbf', '#8a6d3b', '#d255a0', '#5f7d1f', '#c79a00', '#4d5b6a', '#17a2c4', '#7a3b2e']
def scene(M, colour):
    """Nodes, lines and faces with a colour class; hidden faces inside solids are left out"""
    ids = sorted(M.X); at = {n: i for i, n in enumerate(ids)}; names = {'section': {k: r.get('SECT_NAME') for k, r in M['SECT'].items()}, 'material': {k: r.get('NAME') for k, r in M['MATL'].items()}}; th = {k: r.get('NAME') for k, r in M['THIK'].items()}; G = {}
    if colour == 'group':
        for r in M['GRUP'].values():
            for e in r.get('E_LIST') or []: G.setdefault(int(e), r.get('NAME'))
    K = {}; lines, faces, seen = [], [], {}
    for i, e in M.good().items():
        n = [at[x] for x in M.nodes(e)]; t = e.get('TYPE'); shell = t in ('PLATE', 'PLSTRS', 'WALL', 'PLSTRN', 'AXISYM'); s = str(e.get('SECT'))
        c = (th.get(s) or 'Thickness '+s if shell else 'Solid' if t == 'SOLID' else names['section'].get(s) or 'Section '+s) if colour == 'section' else names['material'].get(str(e.get('MATL'))) or 'Material %s' % e.get('MATL') if colour == 'material' else t if colour == 'type' else G.get(i, 'no group'); k = K.setdefault(str(c), len(K))
        if t == 'SOLID':
            for f in FACES.get(len(n), []): q = tuple(n[x] for x in f); seen[frozenset(q)] = None if frozenset(q) in seen else (i, k, q)
        elif shell or len(n) > 2: faces.append((i, k, tuple(n)))
        elif len(n) == 2: lines.append((i, k, n[0], n[1]))
    faces += [v for v in seen.values() if v]
    for i, r in enumerate(M['ELNK'].values()):
        n = r.get('NODE') or []
        if len(n) == 2 and all(int(x) in at for x in n): lines.append((-i-1, K.setdefault('Elastic links', len(K)), at[int(n[0])], at[int(n[1])]))
    sup = sorted({at[int(k)] for t in ('CONS', 'NSPR') for k in M[t] if int(k) in at}); return {'ids': ids, 'X': [[round(float(v), 5) for v in M.X[n]] for n in ids], 'L': lines, 'F': faces, 'S': sup, 'K': [[k, COL[i % len(COL)]] for k, i in sorted(K.items(), key=lambda z: z[1])]}
def picture(S, path, a=-60., e=25., size=(1500, 900), title=''):
    """The same view as a PNG"""
    from PIL import Image, ImageDraw, ImageFont
    X = np.array(S['X'], float); A, E = math.radians(a), math.radians(e); r = np.array([-math.sin(A), math.cos(A), 0]); d = np.array([math.cos(E)*math.cos(A), math.cos(E)*math.sin(A), math.sin(E)]); u = np.cross(d, r); P = np.column_stack([X@r, X@u]); z = X@d; lo, hi = P.min(0), P.max(0); w, h = size; k = min((w-80)/max(hi[0]-lo[0], 1e-6), (h-150)/max(hi[1]-lo[1], 1e-6)); c = (lo+hi)/2; Q = np.column_stack([w/2+(P[:, 0]-c[0])*k, h/2+20-(P[:, 1]-c[1])*k]); im = Image.new('RGB', size, 'white'); D = ImageDraw.Draw(im); col = [x[1] for x in S['K']]; pale = lambda q: tuple(int(int(q[i:i+2], 16)*.45+255*.55) for i in (1, 3, 5)); sun = np.array([.35, -.55, .75])/1
    def tone(q, I):                                                         # bodies: light from above, no see-through
        n = sum((np.cross(X[I[i]]-X[I[0]], X[I[i+1]]-X[I[0]]) for i in range(1, len(I)-1)), np.zeros(3)); s = .62+.38*abs(n@sun)/(np.linalg.norm(n)*np.linalg.norm(sun)+1e-12); return tuple(int(min(255, (int(q[i:i+2], 16)*.6+255*.4)*s)) for i in (1, 3, 5))
    try: F = ImageFont.truetype('arial.ttf', 18)
    except OSError: F = ImageFont.load_default()
    for v in sorted([(np.mean(z[list(f[2])]), 0, f) for f in S['F']]+[((z[l[2]]+z[l[3]])/2, 1, l) for l in S['L']], key=lambda v: v[0]):
        if v[1]: D.line([tuple(Q[v[2][2]]), tuple(Q[v[2][3]])], fill=col[v[2][1]], width=3)
        else: D.polygon([tuple(Q[i]) for i in v[2][2]], fill=tone(col[v[2][1]], v[2][2]) if S.get('solid') else pale(col[v[2][1]]), outline=col[v[2][1]])
    for i in S['S']: x, y = Q[i]; D.polygon([(x, y), (x-7, y+12), (x+7, y+12)], fill='#111111')
    D.text((20, 12), title, fill='#111111', font=F); x, y = 20, 40
    for n, q in S['K'][:24]:
        t = n[:28]; W = D.textlength(t, font=F)+40
        if x+W > w: x, y = 20, y+24
        D.rectangle([x, y+4, x+14, y+18], fill=q); D.text((x+20, y), t, fill='#333333', font=F); x += W
    im.save(path); return path
PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__T__</title>
<style>body{margin:0;font:14px Arial,sans-serif;color:#1c2430;background:#fff;overflow:hidden}canvas{display:block;touch-action:none;cursor:grab}#p{position:fixed;left:12px;top:12px;max-width:300px;max-height:calc(100vh - 24px);overflow:auto;background:#fffffff2;border:1px solid #cfd6de;border-radius:6px;padding:10px 12px}h1{font-size:16px;margin:0 0 6px}label{display:block;margin:3px 0}i{display:inline-block;width:12px;height:12px;margin:0 6px;vertical-align:-1px}#i{margin-top:8px;border-top:1px solid #dde3ea;padding-top:6px;min-height:34px}button{font:inherit;margin:4px 4px 0 0}</style>
<canvas id="c"></canvas><div id="p"><h1></h1><div id="n"></div><div id="k"></div><label><input type="checkbox" id="a"> node numbers</label><label><input type="checkbox" id="e"> element numbers</label><button data-v="-60,25">3D</button><button data-v="0,90">Plan</button><button data-v="-90,0">Side</button><button data-v="0,0">End</button><div id="i">Drag: turn. Shift and drag: move. Wheel: zoom. Click: number of the element.</div></div>
<script>const S=__D__,c=document.getElementById('c'),g=c.getContext('2d'),q=s=>document.getElementById(s);let A=-60,E=25,Z=1,ox=0,oy=0,off=new Set,sel=null,Q=[],W,H,cx;
document.querySelector('h1').textContent=S.title;q('n').textContent=S.ids.length+' nodes, '+S.count+' elements';
S.K.forEach((k,i)=>{const l=document.createElement('label'),b=document.createElement('input'),m=document.createElement('i');b.type='checkbox';b.checked=true;b.onchange=()=>{b.checked?off.delete(i):off.add(i);draw()};m.style.background=k[1];l.append(b,m,k[0]);q('k').append(l)});
let lo=[1e99,1e99,1e99],hi=[-1e99,-1e99,-1e99];S.X.forEach(p=>p.forEach((v,i)=>{lo[i]=Math.min(lo[i],v);hi[i]=Math.max(hi[i],v)}));const C=lo.map((v,i)=>(v+hi[i])/2),R=Math.hypot(...lo.map((v,i)=>hi[i]-v))/2||1;
function tone(q,I){const p=S.X[I[0]],n=[0,0,0];for(let i=1;i<I.length-1;i++){const a=S.X[I[i]].map((v,j)=>v-p[j]),b=S.X[I[i+1]].map((v,j)=>v-p[j]);n[0]+=a[1]*b[2]-a[2]*b[1];n[1]+=a[2]*b[0]-a[0]*b[2];n[2]+=a[0]*b[1]-a[1]*b[0]}const s=.62+.38*Math.abs(n[0]*.35-n[1]*.55+n[2]*.75)/((Math.hypot(...n)||1)*.994);return'rgb('+[1,3,5].map(i=>Math.min(255,(parseInt(q.slice(i,i+2),16)*.6+102)*s|0))+')'}
function draw(){const d=devicePixelRatio||1;W=innerWidth;H=innerHeight;cx=W>700?W/2+165:W/2;c.width=W*d;c.height=H*d;c.style.width=W+'px';c.style.height=H+'px';g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,W,H);
const a=A*Math.PI/180,e=E*Math.PI/180,sa=Math.sin(a),ca=Math.cos(a),se=Math.sin(e),ce=Math.cos(e),k=Math.min(W>700?W-330:W,H*1.6)/2.1/R*Z;Q=S.X.map(p=>{const x=p[0]-C[0],y=p[1]-C[1],z=p[2]-C[2];return[cx+ox+(-sa*x+ca*y)*k,H/2+oy-(-se*ca*x-se*sa*y+ce*z)*k,ce*ca*x+ce*sa*y+se*z]});
const T=[];S.F.forEach(f=>{if(!off.has(f[1]))T.push([f[2].reduce((s,i)=>s+Q[i][2],0)/f[2].length,f])});S.L.forEach(l=>{if(!off.has(l[1]))T.push([(Q[l[2]][2]+Q[l[3]][2])/2,l])});T.sort((x,y)=>x[0]-y[0]);
T.forEach(([,t])=>{const s=sel===t[0],q0=S.K[t[1]][1];g.beginPath();if(t.length===3){t[2].forEach((i,j)=>j?g.lineTo(Q[i][0],Q[i][1]):g.moveTo(Q[i][0],Q[i][1]));g.closePath();g.fillStyle=s?'#ffd400':S.solid?tone(q0,t[2]):q0+'88';g.fill();g.lineWidth=.7;g.strokeStyle=q0}else{g.moveTo(Q[t[2]][0],Q[t[2]][1]);g.lineTo(Q[t[3]][0],Q[t[3]][1]);g.lineWidth=s?6:2.4;g.strokeStyle=s?'#ffb000':q0}g.stroke()});
g.fillStyle='#111';S.S.forEach(i=>{const[x,y]=Q[i];g.beginPath();g.moveTo(x,y);g.lineTo(x-5,y+9);g.lineTo(x+5,y+9);g.fill()});g.font='11px Arial';if(q('a').checked)S.ids.forEach((n,i)=>g.fillText(n,Q[i][0]+4,Q[i][1]-4));if(q('e').checked){g.fillStyle='#0a4';T.forEach(([,t])=>{if(t[0]<0)return;const I=t.length===3?t[2]:[t[2],t[3]];g.fillText(t[0],I.reduce((s,i)=>s+Q[i][0],0)/I.length+3,I.reduce((s,i)=>s+Q[i][1],0)/I.length-3)})}window.T=T}
let m=null,far=0;c.onpointerdown=e=>{m=[e.clientX,e.clientY];far=0;c.setPointerCapture(e.pointerId)};c.onpointermove=e=>{if(!m)return;const x=e.clientX-m[0],y=e.clientY-m[1];far+=Math.abs(x)+Math.abs(y);if(e.shiftKey){ox+=x;oy+=y}else{A-=x*.4;E=Math.max(-90,Math.min(90,E+y*.4))}m=[e.clientX,e.clientY];draw()};
c.onpointerup=e=>{m=null;if(far>4)return;const x=e.clientX,y=e.clientY;let b=null,D=9;for(const[,t]of window.T){if(t.length===3){g.beginPath();t[2].forEach((i,j)=>j?g.lineTo(Q[i][0],Q[i][1]):g.moveTo(Q[i][0],Q[i][1]));g.closePath();const d=devicePixelRatio||1;if(g.isPointInPath(x*d,y*d)){b=t}}else{const p=Q[t[2]],r=Q[t[3]],u=r[0]-p[0],v=r[1]-p[1],s=Math.max(0,Math.min(1,((x-p[0])*u+(y-p[1])*v)/(u*u+v*v||1))),d=Math.hypot(x-p[0]-s*u,y-p[1]-s*v);if(d<=D){D=d;b=t}}}
sel=b?b[0]:null;const I=(b?(b.length===3?b[2]:[b[2],b[3]]):[]).filter(i=>i<S.ids.length);q('i').textContent=b?(b[0]<0?'Elastic link':'Element '+b[0])+' ('+S.K[b[1]][0]+')'+(I.length?', nodes ':'')+I.map(i=>S.ids[i]+' ('+S.X[i].map(v=>+v.toFixed(3)).join(', ')+')').join('; '):'Nothing here.';draw()};
c.addEventListener('wheel',e=>{e.preventDefault();const f=Math.exp(-e.deltaY*.0012);ox=(ox-(e.clientX-cx))*f+e.clientX-cx;oy=(oy-(e.clientY-H/2))*f+e.clientY-H/2;Z*=f;draw()},{passive:false});document.querySelectorAll('button').forEach(b=>b.onclick=()=>{[A,E]=b.dataset.v.split(',').map(Number);Z=1;ox=oy=0;draw()});q('a').onchange=q('e').onchange=draw;onresize=draw;draw()</script></html>"""
def page(S, title, path, count):
    d = json.dumps(dict(S, title=title, count=count), ensure_ascii=False).replace('<', '\\u003c').replace('\u2028', ' ').replace('\u2029', ' '); open(path, 'w', encoding='utf8').write(PAGE.replace('__T__', html.escape(title)).replace('__D__', d)); return path
