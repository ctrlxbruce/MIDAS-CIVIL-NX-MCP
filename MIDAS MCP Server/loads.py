"""Loads as records for a plan. IRC:6-2017 values with their clause. Units kN, m, C. Offsets across the bridge are from the centre line of the girders (or plates), + to the left."""
import itertools, math, re
from typing import Annotated, Literal, Optional
import numpy as np
from pydantic import Field, model_validator
import checks, facts
from bridge import Pos, Zero, line_load
import windload as WL
from core import Strict
from midas_client import MidasError
from parts import chain
r6 = lambda v: round(float(v), 6)+0.0

# ------------------------------------------------------------------ where the loads go
class Deck:
    """Girder lines side by side (beams), or one plate deck. Splits loads between the girders like simple beams between them; the outer girders also take the overhang. The total and the moment are kept."""
    def __init__(self, p, groups, heading=None):
        self.p = p; p.unit(); X = p.now('NODE'); P = lambda n: np.array([X[str(n)][c] for c in 'XYZ'], float); E = p.now('ELEM'); self.beams = True
        if len(groups) == 1:
            from bridge import lookup
            L = [e for e in p.now('GRUP')[str(lookup(p, 'GRUP', 'NAME', groups[0]))].get('E_LIST') or [] if E.get(str(e), {}).get('TYPE') == 'PLATE']
            if L:
                if heading is None: raise MidasError('For a plate deck give heading: the direction of the bridge in degrees from global X (0 = along X).')
                self.beams = False; self.fw = np.array([math.cos(math.radians(heading)), math.sin(math.radians(heading)), 0]); self.left = np.array([-self.fw[1], self.fw[0], 0]); self.P = {e: [P(n) for n in E[str(e)]['NODE'] if n] for e in L}; y = [q@self.left for Q in self.P.values() for q in Q]; self.c = (min(y)+max(y))/2; self.half = (max(y)-min(y))/2; self.area = {e: checks.area(Q) for e, Q in self.P.items()}; s = [q@self.fw for Q in self.P.values() for q in Q]; self.length = sum(self.area.values())/(2*self.half); return
        self.G = [chain(p, g)[0] for g in groups]; n = len(self.G[0]); self.cross = self.skipped = None; m = [re.fullmatch(r'(.+) (?:Bottom chord|Main girder|Edge girder) [LR]', g) for g in groups]
        if len(m) == 2 and all(m) and m[0][1] == m[1][1]:                       # main lines of a truss or arch of steel.py or a cable-stayed deck of general.py: what carries the deck between them?
            have = {r.get('NAME') for r in p.now('GRUP').values()}
            if m[0][1]+' Stringer 1' in have: self.skipped = m[0][1]+' Stringer 1'
            elif m[0][1]+' Cross beams' in have: self.cross = m[0][1]+' Cross beams'
        if any(len(g) != n for g in self.G): raise MidasError('The girder groups have different numbers of elements: %s. Loads across the deck need the same division in every girder.' % ', '.join('%s %d' % (g, len(x)) for g, x in zip(groups, self.G)))
        self.A = [[[P(m) for m in E[str(e)]['NODE'][:2]] for e in g] for g in self.G]; self.L = [[float(np.linalg.norm(b-a)) for a, b in g] for g in self.A]; self.Y = []; self.F = []
        for i in range(n):
            f = sum(g[i][1]-g[i][0] for g in self.A); f = f*[1, 1, 0]; f = f/np.linalg.norm(f); left = np.array([-f[1], f[0], 0]); M = [(g[i][0]+g[i][1])/2 for g in self.A]; c = sum(M)/len(M); self.Y.append([float((m-c)@left) for m in M]); self.F.append(f)
        k = sorted(range(len(self.G)), key=lambda j: self.Y[0][j]); self.G, self.A, self.L = [[q[j] for j in k] for q in (self.G, self.A, self.L)]; self.Y = [[y[j] for j in k] for y in self.Y]; self.names = [groups[j] for j in k]; self.length = sum(sum(x) for x in self.L)/len(self.L)
        if len(k) > 1 and min(b-a for y in self.Y for a, b in zip(y, y[1:])) < .05: raise MidasError('The girder groups are not side by side.')
    def width(self): return 2*self.half if not self.beams else None
    def heading(self): f = self.fw if not self.beams else self.F[0]; return math.degrees(math.atan2(f[1], f[0]))
    def reach(self, group):
        """How far the elements of a group go to the right and to the left of the centre of the girders"""
        from bridge import lookup
        X = self.p.now('NODE'); E = self.p.now('ELEM'); C = [np.mean([(g[i][0]+g[i][1])/2 for g in self.A], axis=0) for i in range(len(self.F))]; o = []
        for n in {n for e in self.p.now('GRUP')[str(lookup(self.p, 'GRUP', 'NAME', group))].get('E_LIST') or [] if str(e) in E for n in E[str(e)]['NODE'][:2]}:
            P = np.array([X[str(n)][c] for c in 'XYZ'], float); i = min(range(len(C)), key=lambda i: abs((P-C[i])@self.F[i])); f = self.F[i]; o.append(float((P-C[i])@np.array([-f[1], f[0], 0])))
        if not o: raise MidasError('Group "%s" has no elements.' % group)
        return min(o), max(o)
    def share(self, i, y):
        Y = self.Y[i]
        if len(Y) == 1: return [1.0]
        j = min(max(int(np.searchsorted(Y, y))-1, 0), len(Y)-2); t = (y-Y[j])/(Y[j+1]-Y[j]); o = [0.0]*len(Y); o[j], o[j+1] = 1-t, t; return o
    def side(self, j, i, y): return y if (self.A[j][i][1]-self.A[j][i][0])@self.F[i] > 0 else -y          # to the left -> along local y of the element
    def level(self):
        """Rows of nodes along the bridge in the level of the girder nodes: [(offset, [(place along, node)])]. Only nodes that hang together with the girders."""
        if hasattr(self, 'rows'): return self.rows
        X = self.p.now('NODE'); C = [(sum(g[i][0] for g in self.A)/len(self.A), sum(g[i][1] for g in self.A)/len(self.A)) for i in range(len(self.F))]; C = [(a, b) if (b-a)@f > 0 else (b, a) for (a, b), f in zip(C, self.F)]; run = [0]+list(itertools.accumulate(float(np.linalg.norm(b-a)) for a, b in C)); wide = max(abs(y) for r in self.Y for y in r)+8; at = {}
        def place(n):
            if n not in at:
                P = np.array([X[str(n)][c] for c in 'XYZ'], float); o = None; at[n] = None
                for i, ((a, b), f) in enumerate(zip(C, self.F)):
                    l = run[i+1]-run[i]; t = float((P-a)@f)
                    if (t > -1e-6 or i == 0 and t > -wide) and (t < l+1e-6 or i == len(C)-1 and t < l+wide): o = (i, t, l); break
                if o:
                    i, t, l = o; a, b = C[i]; f = self.F[i]; y = float((P-a)@np.array([-f[1], f[0], 0])); z = a[2]+(b[2]-a[2])*t/l
                    if abs(P[2]-z) < .02 and abs(y) < wide: at[n] = (round(run[i]+t, 5), y)
            return at[n]
        E = self.p.now('ELEM'); near = {}
        for e in E.values():
            if e.get('TYPE') == 'BEAM': a, b = e['NODE'][:2]; near.setdefault(a, []).append(b); near.setdefault(b, []).append(a)
        see = {n for g in self.G for e in g for n in E[str(e)]['NODE'][:2]}; st = list(see)
        while st:
            for n in near.get(st.pop(), []):
                if n not in see and place(n): see.add(n); st.append(n)
        L = sorted((*place(n)[::-1], n) for n in see if place(n)); R = []
        for y, s, n in L:
            if R and y-R[-1][0] < .004: R[-1][1].append((s, n))
            else: R.append((y, [(s, n)]))
        self.rows = [(y, sorted(r)) for y, r in R if len(r) > 1 and max(s for s, _ in r)-min(s for s, _ in r) > .75*run[-1]]; return self.rows
    def over(self, y): return bool(self.beams and self.cross and self.Y[0][0]+.05 < y < self.Y[0][-1]-.05)
    def on_cross(self, case, y1, y2, q, group):
        """Deck without stringers: each cross beam takes the deck from the middle of one panel to the middle of the next, at its true place across. The total and the moments are kept."""
        if not hasattr(self, 'XB'):
            from bridge import lookup
            X = self.p.now('NODE'); E = self.p.now('ELEM'); P = lambda n: np.array([X[str(n)][c] for c in 'XYZ'], float); f = self.F[0]; left = np.array([-f[1], f[0], 0]); S = [v@f for g in self.A for a in g for v in a]; yc = sum((g[0][0]+g[0][1])/2@left for g in self.A)/len(self.A); R = {}
            for e in self.p.now('GRUP')[str(lookup(self.p, 'GRUP', 'NAME', self.cross))].get('E_LIST') or []:
                if str(e) in E: a, b = (P(n) for n in E[str(e)]['NODE'][:2]); R.setdefault(round(float((a+b)/2@f-min(S)), 3), []).append((e, float(a@left-yc), float(b@left-yc)))
            K = sorted(R); cut = [0.0]+[(a+b)/2 for a, b in zip(K, K[1:])]+[float(max(S)-min(S))]; self.XB = [(b-a, R[k]) for k, a, b in zip(K, cut, cut[1:])]
        total = 0
        for t, R in self.XB:
            if y2-y1 < 1e-9:
                r = next((r for r in R if min(r[1:])-1e-6 <= y1 <= max(r[1:])+1e-6), None)
                if not r: raise MidasError('A cross beam of "%s" does not reach the load at %.3f m.' % (self.cross, y1))
                line_load(self.p, r[0], case, 0, typ='CONLOAD', D=[round((y1-r[1])/(r[2]-r[1]), 6), 0, 0, 0], P=[r6(-q*t), 0, 0, 0], group=group, at=0); total += q*t; continue
            for e, a, b in R:
                lo, hi = max(min(a, b), y1), min(max(a, b), y2)
                if hi-lo > 1e-6: d = sorted(((lo-a)/(b-a), (hi-a)/(b-a))); line_load(self.p, e, case, 0, D=[round(d[0], 6), round(d[1], 6), 0, 0], P=[r6(-q*t), r6(-q*t), 0, 0], group=group, at=0); total += q*t*(hi-lo)
        return total
    def nodal(self, case, y, q, group):
        """Line load of q kN per m of bridge, down, as nodal loads: on the row of nodes at the offset y, else shared between the rows on both sides, beyond the last row with its moment. Total and moment are kept."""
        R = self.level(); k = min(range(len(R)), key=lambda i: abs(R[i][0]-y)); total = 0
        if abs(R[k][0]-y) < .005 or not R[0][0] < y < R[-1][0]: S = [(R[k], 1.0)]
        else: k = next(i for i in range(len(R)) if R[i][0] > y); u = (y-R[k-1][0])/(R[k][0]-R[k-1][0]); S = [(R[k-1], 1-u), (R[k], u)]
        Y0 = [sum(r[j] for r in self.Y)/len(self.Y) for j in range(len(self.G))]; T = [sum(x) for x in self.L]; E = self.p.now('ELEM'); own = {n: s for _, r in R for s, n in r}; end = [sorted(own[n] for e in (g[0], g[-1]) for n in E[str(e)]['NODE'][:2] if n in own) for g in self.G]
        def line(v, y):          # value at the offset y, straight on beyond the outer girders
            if len(Y0) == 1: return v[0]
            j = min(max(int(np.searchsorted(Y0, y)), 1), len(Y0)-1); return v[j-1]+(v[j]-v[j-1])*(y-Y0[j-1])/(Y0[j]-Y0[j-1])
        wide = {}; S_ = self.p.now('SECT'); own_g = {e for g in self.G for e in g}
        for i, e in E.items():          # width of the slab strip that starts or ends at a node
            if e.get('TYPE') == 'BEAM' and int(i) not in own_g and (e['NODE'][0] in own or e['NODE'][1] in own):
                b = (S_.get(str(e.get('SECT'))) or {}).get('SECT_BEFORE') or {}; v = (b.get('SECT_I') or {}).get('vSIZE') or []
                if b.get('SHAPE') == 'SB' and len(v) > 1 and not b.get('USERDEF_OFFSET_ZI'): [wide.setdefault(n, float(v[1])) for n in e['NODE'][:2]]
        Q = q*line(T, y)
        for (yr, r), u in S:
            s = [a for a, _ in r]; a, b = min(line([e[0] for e in end], yr), s[0]), max(line([e[-1] for e in end], yr), s[-1]); cut = [a]+[(m+n)/2 for m, n in zip(s, s[1:])]+[b]; w = [wide.get(n, 0) for _, n in r]; tile = [a]+[a+v for v in itertools.accumulate(w)]
            if all(w) and abs(tile[-1]-b) < .01 and all(c-.01 < m < d+.01 for c, m, d in zip(tile, s, tile[1:])): cut = tile[:-1]+[b]          # slab strips side by side: each node takes the width of its strip
            arm = y-yr if len(S) == 1 and abs(y-yr) >= .005 else 0
            for (p_, n), c1, c2 in zip(r, cut, cut[1:]):
                F = u*Q*(c2-c1)/(b-a); total += F; f = self.F[min(max(int(np.searchsorted(list(itertools.accumulate(self.L[0])), p_)), 0), len(self.F)-1)]
                if abs(F) > 1e-9: self.p.item('CNLD', n, {'LCNAME': case, 'GROUP_NAME': group, 'FX': 0, 'FY': 0, 'FZ': r6(-F), 'MX': r6(-F*arm*f[0]), 'MY': r6(-F*arm*f[1]), 'MZ': 0})
        return total
    def down(self, case, y1, y2, q, group, shift=0.0):
        """Vertical load: q in kN/m2 between y1 and y2, or in kN/m along y1 when y1 = y2. + is down. shift moves the whole load to the left (beams only)."""
        y1, y2 = min(y1, y2), max(y1, y2); total = 0
        if not self.beams:
            if y2-y1 < 1e-9: raise MidasError('On a plate deck a line load needs a width: give from and to (for a crash barrier its base width) and the load in kN/m2.')
            if y1 < -self.half-1e-6 or y2 > self.half+1e-6: raise MidasError('The strip %.3f to %.3f is outside the deck (%.3f to %.3f).' % (y1, y2, -self.half, self.half))
            for e, Q in self.P.items():
                y = [v@self.left-self.c for v in Q]; f = covered(y, [v@self.fw for v in Q], y1, y2)/self.area[e]
                if f > 1e-9: self.press(e, case, [0, 0, -1], q*f, group); total += q*f*self.area[e]
            return total
        if self.cross and not shift:
            u, v = max(y1, self.Y[0][0]), min(y2, self.Y[0][-1])
            if y2-y1 < 1e-9 and self.over(y1): return self.on_cross(case, y1, y2, q, group)
            if v-u > 1e-9: return self.on_cross(case, u, v, q, group)+sum(self.down(case, a, b, q, group) for a, b in ((y1, u), (v, y2)) if b-a > 1e-9)          # beyond the trusses: on the trusses, as before
        if self.skipped and not any(self.skipped in x for x in self.p.warn): self.p.warn.append('This deck has stringers, but the loads go straight to the outer lines: stringers and cross beams get nothing. For deck loads give the stringer groups ("%s" and the others).' % self.skipped)
        for i in range(len(self.F)):
            Y = self.Y[i]; Lat = lambda y: float(np.interp(y, Y, [L[i] for L in self.L])) if len(Y) > 1 and Y[0] <= y <= Y[-1] else self.L[0][i] if len(Y) == 1 else self.L[0][i]+(self.L[-1][i]-self.L[0][i])*(y-Y[0])/(Y[-1]-Y[0]); w = [0.0]*len(Y); t = 0
            cut = [y1]+[y for y in Y if y1 < y < y2]+[y2] if y2 > y1 else None
            for a, b in zip(cut, cut[1:]) if cut else [(y1, y1)]:
                m = (a+b)/2; Q = q*((b-a) if cut else 1)*Lat(m); total += Q; t -= Q*(m-Y[0]) if len(Y) == 1 else 0
                for j, s in enumerate(self.share(i, m)): w[j] += s*Q
            for j in range(len(Y)):
                e, l = self.G[j][i], self.L[j][i]
                if abs(w[j]) > 1e-9: line_load(self.p, e, case, -w[j]/l, group=group, at=self.side(j, i, shift+(-t/w[0] if len(Y) == 1 else 0)))
        return total
    def press(self, e, case, v, q, group):
        d = {(1, 0, 0): 'GX', (0, 1, 0): 'GY', (0, 0, 1): 'GZ'}; k = tuple(int(round(abs(x))) if abs(abs(x)-round(abs(x))) < 1e-9 else 2 for x in v); r = {'CMD': 'PRES', 'ELEM_TYPE': 'PLATE', 'FACE_EDGE_TYPE': 'FACE', 'OPT_PROJECTION': False, 'LCNAME': case, 'GROUP_NAME': group}
        if k in d: r['DIRECTION'] = d[k]; q = q*sum(v)
        else: r['DIRECTION'] = 'VECTOR'; r['VECTORS'] = [r6(x) for x in v]
        self.p.item('PRES', e, dict(r, FORCES=[r6(q), 0, 0, 0, 0]))
    def push(self, case, force, way, height, group, moment=True, couple=False):
        """Horizontal force (kN in all) spread evenly over the deck, 'along' or 'across' (+ left), at a height above the node line. On beams the height is the eccentricity of the beam load, measured from the offset point. couple = up and down loads instead (trusses, whose chords take no torsion)."""
        if not self.beams:
            v = self.fw if way == 'along' else self.left; A = sum(self.area.values())
            for e in self.P: self.press(e, case, v, force/A, group)
            if moment and height and way == 'across': self.roll(case, -force*height, group)
            elif moment and height: self.pitch(case, force*height, group)
            return
        T = sum(sum(x) for x in self.L); up = height if moment and not couple else 0; moment = moment and couple
        for i, f in enumerate(self.F):
            v = f if way == 'along' else np.array([-f[1], f[0], 0])
            for j in range(len(self.G)):
                for a, d in enumerate(('GX', 'GY')):
                    if abs(v[a]) > 1e-9: line_load(self.p, self.G[j][i], case, force/T*v[a], d, group=group, at=up)
                if moment and height and way == 'along':                    # moment about the left axis
                    for a, d in enumerate(('GX', 'GY')):
                        u = (-f[1], f[0])[a]
                        if abs(u) > 1e-9: line_load(self.p, self.G[j][i], case, force/T*height*u, d, 'UNIMOMENT', group=group)
        if moment and height and way == 'across': self.roll(case, -force*height, group)
    def roll(self, case, M, group):
        """Moment about the bridge axis as up and down loads on the girders (or a torsion on a single one)"""
        if not self.beams:
            I = sum(self.area[e]*(sum(Q)/len(Q)@self.left-self.c)**2 for e, Q in self.P.items())
            for e, Q in self.P.items(): self.press(e, case, [0, 0, 1], M*(sum(Q)/len(Q)@self.left-self.c)/I, group)
            return
        T = sum(self.L[0]) if len(self.G) == 1 else None
        for i in range(len(self.F)):
            Y = self.Y[i]; m = M*sum(L[i] for L in self.L)/sum(sum(x) for x in self.L)
            if T: line_load(self.p, self.G[0][i], case, m/self.L[0][i], 'LX', 'UNIMOMENT', group=group); continue
            for j, y in enumerate(Y): line_load(self.p, self.G[j][i], case, m*y/sum(v*v for v in Y)/self.L[j][i], group=group, at=0)
    def pitch(self, case, M, group):
        c = sum(self.area[e]*(sum(Q)/len(Q)) for e, Q in self.P.items())/sum(self.area.values()); I = sum(self.area[e]*((sum(Q)/len(Q)-c)@self.fw)**2 for e, Q in self.P.items())
        for e, Q in self.P.items(): self.press(e, case, [0, 0, -1], M*((sum(Q)/len(Q)-c)@self.fw)/I, group)
def covered(y, x, a, b):
    """Area of the part of a polygon between two lines y = a and y = b"""
    P = list(zip(x, y))
    for s, k in ((1, a), (-1, -b)):
        o = []
        for (p, q) in zip(P, P[1:]+P[:1]):
            u, v = s*p[1]-k, s*q[1]-k
            if u >= 0: o.append(p)
            if u*v < 0: t = u/(u-v); o.append((p[0]+(q[0]-p[0])*t, p[1]+(q[1]-p[1])*t))
        P = o
        if len(P) < 3: return 0.0
    return abs(sum(p[0]*q[1]-q[0]*p[1] for p, q in zip(P, P[1:]+P[:1])))/2

# ------------------------------------------------------------------ permanent loads
class Load(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20, description='Load case')]; from_offset: Annotated[float, Field(description='m from the centre line of the girders, + left')]; to_offset: Annotated[Optional[float], Field(description='Empty = a line load at from_offset')] = None
    line: Annotated[Optional[float], Field(gt=0, description='kN per m of bridge, down; for a strip it is spread over its width')] = None; pressure: Annotated[Optional[float], Field(gt=0, description='kN/m2, down')] = None; thickness: Annotated[Optional[float], Field(gt=0, description='m')] = None; unit_weight: Annotated[Optional[float], Field(gt=0, description='kN/m3: 22 bituminous; concrete 25, 26 or 27 by steel content (cl. 203)')] = None
    place: Annotated[Literal['auto', 'beams', 'nodes'], Field(description='nodes = nodal loads on the nodes at its offset; beams = beam loads on the girders; auto = nodes for a crash barrier or parapet, beams for all others')] = 'auto'
    @model_validator(mode='after')
    def ok(self):
        n = (self.line is not None)+(self.pressure is not None)+(self.thickness is not None)
        if n != 1: raise ValueError('give one of: line, pressure, thickness with unit_weight')
        if (self.thickness is None) != (self.unit_weight is None): raise ValueError('thickness and unit_weight belong together')
        if self.to_offset is None and self.line is None: raise ValueError('pressure and thickness need to_offset')
        if self.to_offset is not None and abs(self.to_offset-self.from_offset) < 1e-9: raise ValueError('the strip has no width')
        return self
def permanent(p, deck, items, typ, group=None, cs=False):
    o = []
    for q in items:
        t = 'CS' if cs else typ(q); c = p.case('CS '+q.name[:17], t, 'Only for the stages') if cs else p.case(q.name, t); g = p.group('LDGR', group or c); b = q.to_offset if q.to_offset is not None else q.from_offset; v = q.pressure if q.pressure else q.thickness*q.unit_weight if q.thickness else q.line/(abs(b-q.from_offset) or 1); on = q.place == 'nodes' or q.place == 'auto' and deck.beams and bool(re.search('barrier|parapet', q.name, re.I))
        if on and not deck.beams: raise MidasError('Nodal loads are made on girder decks only. On a plate deck give the barrier as a strip with its base width.')
        m = (q.from_offset+b)/2; held = deck.over(m)
        if on and held and q.place == 'nodes': p.warn.append('%s: as asked, nodal loads on the nodes of the outer lines; the cross beams get no bending from it. Take place auto or beams to load the cross beams.' % q.name)
        elif held: on = False          # no nodes between the trusses
        W = deck.nodal(c, (q.from_offset+b)/2, v*(abs(b-q.from_offset) or 1), g) if on else deck.down(c, q.from_offset, b, v, g); o.append({'case': c, 'put_on': 'nodes' if on else 'cross beams' if held else 'beams' if deck.beams else 'plates', 'type': t, 'load': '%g %s' % (r6(v), 'kN/m2' if q.to_offset is not None else 'kN/m'), 'from': q.from_offset, 'to': b, 'total_kN': round(W, 3)})
    p.info['loads'] = p.info.get('loads', [])+o; p.info['deck_length_m'] = round(deck.length, 3)
    if deck.beams and deck.cross and not cs: p.notes.append('This deck has no stringers: each cross beam takes the deck loads of half a panel on both sides, at their true place across, as beam loads at the deck top. A line load, also a crash barrier, is a point load on every cross beam, because there are no nodes at its place. Loads on or outside the outer lines stay on these. Offsets are from the centre of the deck, + to the left when looking along the bridge.')
    elif deck.beams and not cs: p.notes.append('A crash barrier goes on as nodal loads at its centre line (shared between the rows of nodes beside it when there is no row there); all other loads are beam loads measured from the offset point of the section (deck top), not from the centroid. Loads between two girders are shared like on a simple beam; loads outside the outer girders make the outer one take more than the load and the next one less (uplift). Offsets are from the centre of the girders, + to the left when looking along the bridge.')

# ------------------------------------------------------------------ traffic: IRC:6 clauses 204 to 208
# spacings after Amendment 10: the first trailer axle of the SV stands 5.427 m behind the tractor
AXLES = {'Class A': ([27, 27, 114, 114, 68, 68, 68, 68], [1.1, 3.2, 1.2, 4.3, 3, 3, 3]), 'Class B': ([16, 16, 68, 68, 41, 41, 41, 41], [1.1, 3.2, 1.2, 4.3, 3, 3, 3]), 'Class 70R wheeled': ([80, 120, 120, 170, 170, 170, 170], [3.96, 1.52, 2.13, 1.37, 3.05, 1.37]), 'SV 385 t': ([60, 95, 95]+[180]*20, [3.2, 1.37, 5.427]+[1.5]*19), 'Fatigue train': ([36, 42, 42, 120, 140, 140, 36, 42, 42], [4.5, 1.4, 20, 4.5, 1.4, 20, 4.5, 1.4])}
def impact(kind, L, steel):
    """Impact fraction, cl. 208"""
    if kind == 'A':
        k = lambda L: 9/(13.5+L) if steel else 4.5/(6+L); return k(min(max(L, 3), 45))
    if kind == 'T': return (.25 if L <= 5 else .25-.15*(L-5)/4) if L < 9 else .10 if steel or L <= 39 else impact('A', L, steel)
    if kind == 'W': return .25 if L <= (22.5 if steel else 12) else impact('A', L, steel)
    return 0.0
def congestion(L): return 1.0 if L <= 10 else float(np.interp(L, [10, 30, 40, 50, 60, 70], [1.15, 1.15, 1.30, 1.45, 1.60, 1.70]))
def footway(L, W, crowd):
    """kN/m2, cl. 206.1 and 206.3 in the units of Amendment 10. Crowd load is 5 kN/m2 without reduction"""
    return 5.0 if crowd else 4.0 if L <= 7.5 else 4-(40*L-300)/900 if L <= 30 else (4-2.6+48/L)*(16.5-W)/15
def lanes_for(cw):
    """Design lanes, Table 6"""
    if cw < 4.25: raise MidasError('A carriageway below 4.25 m is not in Table 6 of IRC:6.')
    for b, n in ((5.3, 1), (9.6, 2), (13.1, 3), (16.6, 4), (20.1, 5), (23.6, 6)):
        if cw < b: return n
    raise MidasError('Table 6 of IRC:6 ends at a carriageway of 23.6 m.')
def pack(seq, cw, strip=7.25):
    """Distances of the vehicle centres from the kerb when they stand as close to it as Table 6A allows; None if they do not fit"""
    g = 1.2 if cw >= 6.1 else max(.4, cw-4.9); start, last, o = 0.0, None, []
    for i, v in enumerate(seq):
        end = i == len(seq)-1
        if v == 'A':
            e = .15 if last is None else max(start, last+(g if seq[i-1] == 'A' else 0)); o.append(e+1.15); last = start = e+2.3
            if end and last+.15 > cw+1e-6: return None
        else:
            e = 1.2 if last is None else max(start, last+1.2); zone = strip if last is None or end else 7.0; o.append(e+1.395); last = e+2.79; start = start+zone
            if end and (last+1.2 > cw+1e-6 or len(seq) > 1 and start > cw+1e-6): return None
    return o
def arrangements(left, right, sv=False, fatigue=False):
    """[(name, [(vehicle 'A' or 'R', offset)])] with vehicles close to the left and to the right kerb"""
    cw = left-right; n = lanes_for(cw); S = [('A',)*n]
    if n >= 2:
        for r in range(1, n//2+1): S += sorted(set(itertools.permutations('R'*r+'A'*(n-2*r))))
    o, seen = [], set()
    for s in S:
        d = pack(s, cw)                                                    # Table 2 of Amendment 10: 70R + A from 9.7 m, 70R + 2A from 13.2 m, 2 x 70R from 14.5 m, 70R + 3A from 16.7 m
        if d is None: continue
        for side, pos in (('L', [left-x for x in d]), ('R', [right+x for x in d])):
            k = tuple(sorted((v, round(y, 3)) for v, y in zip(s, pos)))
            if k not in seen: seen.add(k); o.append((''.join(s), side, list(k)))
    if n >= 2 and not any('R' in s for s, _, _ in o): o += [('R', 'L', [('R', round(left-2.595, 3))]), ('R', 'R', [('R', round(right+2.595, 3))])]          # 9.6 to 9.7 m: a 70R alone
    c = {}
    for s, side, k in o:
        b = '+'.join('%dx%s' % (s.count(v), {'A': 'A', 'R': '70R'}[v]) for v in 'RA' if v in s); c[b] = c.get(b, 0)+1; yield ('LL %s %d' % (b, c[b])), side, k
    if sv: yield 'SV', 'M', [('S', round((left+right)/2+.3, 3))]; yield 'SV 2', 'M', [('S', round((left+right)/2-.3, 3))]
    if fatigue: yield 'FATIGUE', 'L', [('F', round(left-1.345, 3))]; yield 'FATIGUE 2', 'R', [('F', round(right+1.345, 3))]
WHEEL = {'A': 1.8, 'R': 1.93, 'S': 1.8, 'F': 1.68}; VEH = {'A': 'Class A', 'R': 'Class 70R', 'S': 'SV 385t', 'F': 'Fatigue train'}
lane_name = lambda v, y: '%s %+.3f' % ({'A': 'A', 'R': '70R', 'S': 'SV', 'F': 'FAT'}[v], y)
class OwnVehicle(Strict): name: Annotated[str, Field(min_length=1, max_length=20)]; axles: Annotated[list[Pos], Field(min_length=1, max_length=60, description='kN')]; spacing: Annotated[list[Pos], Field(description='m between the axles')]; front: Zero = 0; rear: Zero = 0; nose_to_tail: Annotated[float, Field(ge=0, description='Smallest distance to the next vehicle, m')]
def vehicles(p, names, own=(), sv=False, foot=None, fatigue=False):
    p.unit(); code = {str(r.get('CODE')) for r in p.have('MVCD').values()}
    if code-{'INDIA'}: raise MidasError('The moving load code of the model is %s, not INDIA. Change it only when the user wants that.' % ', '.join(code))
    if not code: p.add('MVCD', {'CODE': 'INDIA'})
    from bridge import same
    B = {'MVLD_CODE': 7, 'STANDARD_CODE': 'IRC:6-2000'}
    for n in names: p.named('MVHL', 'VEHICLE_LOAD_NAME', n, dict(B, VEHICLE_LOAD_NUM=1, VEHICLE_TYPE_NAME=n))
    U = [OwnVehicle(name=VEH['S'], axles=AXLES['SV 385 t'][0], spacing=AXLES['SV 385 t'][1], nose_to_tail=90)] if sv else []
    if fatigue: U.append(OwnVehicle(name=VEH['F'], axles=AXLES['Fatigue train'][0], spacing=AXLES['Fatigue train'][1], nose_to_tail=500))
    for v in U+list(own):
        if len(v.spacing) != len(v.axles)-1: raise MidasError('%s: %d axles need %d spacings.' % (v.name, len(v.axles), len(v.axles)-1))
        r = dict(B, VEHICLE_LOAD_NAME=v.name, VEHICLE_LOAD_NUM=2, USER_LOAD_TYPE='Wheeled', VEH_IN={'D1': v.front, 'D2': v.rear, 'NOSE_TAIL_DIST': v.nose_to_tail}, LOAD_ITEMS=[{'POINT_LOAD': a, 'POINT_DIST': d} for a, d in zip(v.axles, v.spacing+[0])])
        if any(q.get('VEHICLE_LOAD_NAME') == v.name for q in p.now('MVHL').values()): p.notes.append('Vehicle "%s" was in the model already.' % v.name); continue
        p.add('MVHL', r)
    if foot: p.named('MVHL', 'VEHICLE_LOAD_NAME', 'Footway', dict(B, VEHICLE_LOAD_NUM=1, VEHICLE_TYPE_NAME='Footway', VEH_IN={'FOOTWAY': r6(foot[0]), 'FOOTWAY_WIDTH': foot[1]}))
    if sv: p.warn.append('SV 385 t: axle loads and spacings of Fig. 6. The wheel spacing 1.8 m across is a simplification of the tyre groups in Fig. 6A.')
class Traffic(Strict):
    girder_groups: Annotated[list[str], Field(min_length=1, max_length=30, description='Structure groups of all girders, such as ["B1 G1", "B1 G2", "B1 G3"]')]; left_kerb: Annotated[float, Field(description='Inner face of the left kerb or barrier, m from the centre of the girders, + left')]; right_kerb: float
    impact_span: Annotated[float, Field(gt=0, description='Span for the impact factor, cl. 208.5')]; steel: Annotated[bool, Field(description='Steel or composite bridge (impact)')]; cross_beam_group: Annotated[Optional[str], Field(description='Structure group of the deck strips or cross beams, needed for several girders')] = None
    special_vehicle: Annotated[bool, Field(description='SV 385 t of cl. 204.5: for every new bridge except on rural, village and district roads, unless the authority says otherwise')] = False; fatigue: Annotated[bool, Field(description='Also the fatigue load train of cl. 204.6 (Amendment 8) as own cases, in one lane, with 40 % impact')] = False; congestion: Annotated[bool, Field(description='Separate cases with the congestion factor of Table 7, when the authority asks for it')] = False
    @model_validator(mode='after')
    def ok(self):
        if self.left_kerb <= self.right_kerb: raise ValueError('left_kerb must be larger than right_kerb (+ is left)')
        return self
def lanes(p, q):
    """Line lanes for all arrangements. Returns {name: lane number}"""
    d = Deck(p, q.girder_groups)
    if not d.beams: raise MidasError('Line lanes need beam elements. For a plate deck make surface lanes with midas_surface_lanes.')
    if len(d.G) > 1 and not q.cross_beam_group: raise MidasError('Several girders need cross_beam_group, so that MIDAS spreads the wheels over the girders.')
    if q.cross_beam_group:
        from bridge import lookup
        lookup(p, 'GRUP', 'NAME', q.cross_beam_group)
    reach = d.reach(q.cross_beam_group) if q.cross_beam_group else (min(min(y) for y in d.Y), max(max(y) for y in d.Y))
    if len(d.G) > 1 and (q.left_kerb > reach[1]+1.5 or q.right_kerb < reach[0]-1.5): p.warn.append('The kerbs are far outside the cross beam group. MIDAS stops when a wheel stands beyond the cross beams: the cross beams must reach under the kerbs.')
    A = list(arrangements(q.left_kerb, q.right_kerb, q.special_vehicle, q.fatigue)); want = sorted({x for _, _, k in A for x in k}); ref = len(d.G)//2; out_ = {}; reach = d.reach(q.cross_beam_group) if q.cross_beam_group else (min(min(y) for y in d.Y), max(max(y) for y in d.Y)); far = []
    for v, y in want:
        n = lane_name(v, y); f = {'A': impact('A', q.impact_span, q.steel), 'S': 0.0, 'F': .4}.get(v)
        if v == 'R': f = max(impact('W', q.impact_span, q.steel), impact('T', q.impact_span, q.steel))
        if len(d.G) > 1 and (y+WHEEL[v]/2 > reach[1]+1e-6 or y-WHEEL[v]/2 < reach[0]-1e-6): far.append(n)
        out_[n] = r = {'COMMON': {'LL_NAME': n, 'LOAD_DIST': 'CROSS' if q.cross_beam_group else 'LANE', 'GROUP_NAME': q.cross_beam_group or '', 'SKEW_START': 0, 'SKEW_END': 0, 'MOVING': 'BOTH', 'WHEEL_SPACE': WHEEL[v], 'WIDTH': 0, 'OPT_AUTO_LANE': False, 'ALLOW_WIDTH': 0}, 'LANE_ITEMS': [{'ELEM': d.G[ref][i], 'ECC': r6(d.Y[i][ref]-y), 'SPAN': 0, 'IMPACT_SPAN': 0, 'IMPACT_FACTOR': round(f, 5)} for i in range(len(d.F))]}
        if any((x.get('COMMON') or {}).get('LL_NAME') == n for x in p.now('LLANID').values()): raise MidasError('Lane "%s" is in the model already. Delete the old lanes or keep them.' % n)
        p.add('LLANID', r)
    n = lanes_for(q.left_kerb-q.right_kerb); got = {(sum(v == 'R' for v, _ in k), sum(v == 'A' for v, _ in k)) for _, _, k in A}; no = ['%d x 70R + %d x Class A' % (r, n-2*r) for r in range(n//2+1) if (r, n-2*r) not in got]
    if no: p.warn.append('Not made, because the vehicles do not fit with the 7.25 m strip of Table 6A for each Class 70R: %s. Decide whether it must be added.' % ', '.join(no))
    if far: p.warn.append('A wheel of the lanes %s stands beyond the ends of the cross beam group. MIDAS stops the analysis for this: the deck strips or cross beams must reach under every wheel.' % ', '.join(far[:6]))
    p.info.update(carriageway_m=round(q.left_kerb-q.right_kerb, 3), design_lanes=lanes_for(q.left_kerb-q.right_kerb), impact_percent={'Class A': round(100*impact('A', q.impact_span, q.steel), 2), 'Class 70R wheeled': round(100*impact('W', q.impact_span, q.steel), 2), 'Class 70R tracked': round(100*impact('T', q.impact_span, q.steel), 2)}, lanes=list(out_), arrangements=[{'case': n, 'vehicles': [lane_name(*x) for x in k]} for n, _, k in A])
    if q.special_vehicle: p.notes.append('SV: 300 mm each side of the centre of the carriageway (cl. 204.5.3), no impact (cl. 204.5.4).')
    p.notes += ['Impact is written as a fixed factor in the lanes. For Class 70R the larger of wheeled and tracked is used for the whole vehicle.', 'For cross girders and the deck slab the impact goes with their own span (cl. 208.5, note), not with the span of the bridge.', 'Lane eccentricity in MIDAS is + to the right; the lane names here are + to the left.']; return d, A
def moving(p, q, make_lanes=True):
    d, A = lanes(p, q) if make_lanes else (Deck(p, q.girder_groups), list(arrangements(q.left_kerb, q.right_kerb, q.special_vehicle, q.fatigue))); have = {(x.get('COMMON') or {}).get('LL_NAME') for x in p.now('LLANID').values()}; cw = q.left_kerb-q.right_kerb; n = lanes_for(cw); used = {v for _, _, k in A for v, _ in k}
    vehicles(p, [VEH[v] for v in 'AR' if v in used], sv='S' in used, fatigue='F' in used); C = []; cf = congestion(q.impact_span)
    for name, _, k in A:
        miss = [lane_name(*x) for x in k if lane_name(*x) not in have]
        if miss: raise MidasError('Lanes are missing: %s. Run midas_lane_generator with the same input first.' % ', '.join(miss))
        for tag, s in [('', 1)]+([(' CF', cf)] if q.congestion and k[0][0] in 'AR' and cf > 1 else []):
            if any(x.get('LCNAME') == name+tag for x in p.now('MVLDID').values()): raise MidasError('Moving load case "%s" is in the model already.' % (name+tag))
            sub = [{'SCALE_FACTOR': round(s, 4), 'MIN_NUM_LOADED_LANES': 0, 'MAX_NUM_LOADED_LANES': len(L), 'VEHICLE_CLASS_1': VEH[v], 'SELECTED_LANES': L} for v in 'ARSF' for L in [[lane_name(*x) for x in k if x[0] == v]] if L]
            p.add('MVLDID', {'LCNAME': name+tag, 'DESC': {'S': 'IRC:6-2017 cl. 204.5', 'F': 'IRC:6-2017 cl. 204.6'}.get(k[0][0], 'IRC:6-2017 Table 6A'), 'SCALE_FACTOR': [1, .9, .8, .8], 'NUM_LOADED_LANES': len(k), 'SUB_LOAD_ITEMS': sub}); C.append(name+tag)
    if not p.have('MVCTID'): p.add('MVCTID', facts.control(0 if q.steel else 1), 1)
    p.info['moving_load_cases'] = C
    if cw < 5.3:
        c = p.case('LL remaining 500', 'L', 'Carriageway beside Class A, 5 kN/m2', True); g = p.group('LDGR', c); W = d.down(c, q.left_kerb-2.45, q.right_kerb, 5.0, g); p.info['remaining_width_total_kN'] = round(W, 2); p.notes.append('Single lane: the width beside Class A (standing left) has 5 kN/m2 as the static case "%s". midas_irc_combinations adds it to the live load (group footway), also to the lane at the right kerb, which is on the safe side.' % c)
    if n > 2: p.notes.append('Reduction for lanes (Table 8): 1, 0.9, 0.8, 0.8 for 2, 3, 4, 5 loaded lanes. MIDAS counts a Class 70R as one lane, IRC as two; results with 70R are then on the safe side.')
    if q.fatigue: p.notes.append('FATIGUE: one 400 kN truck between two 120 kN trucks, 20 m apart, 40 % impact, one lane, 150 mm from the kerb (Fig. 7A, 7B). The stress range is maximum less minimum of these cases with factor 1; within 6 m of an expansion joint multiply by 1.3 (1 - x/26). 2 million cycles on national and state highways, 0.5 million on other roads, no check on rural roads. These cases go into no load combination.')
    if not q.special_vehicle: p.notes.append('No special vehicle was asked for. Amendment 10 wants the SV loading for new bridges unless the road is rural, a village or a district road or the authority decides otherwise: ask the user.')
    if q.congestion: p.notes.append('Cases ending in CF have the congestion factor %.3f (Table 7). Do not add braking, centrifugal, temperature or eccentricity effects to them (cl. 204.4).' % cf)
    p.info['hand_check_one_lane_simple_span'] = {k: dict(zip(('moment_kNm', 'end_shear_kN'), [round(v, 1) for v in simple(k, q.impact_span)])) for k in ('Class A', 'Class 70R wheeled', 'Class 70R tracked')}; p.notes.append('hand_check: largest moment and end shear of one vehicle on a simple beam with the impact span, without impact. Compare it with a single-lane result.')
def simple(kind, L):
    """Largest moment and end shear of one vehicle on a simple beam, without impact (one train)"""
    if kind == 'Class 70R tracked': c = min(4.57, L); w = 700/4.57; return w*c*(L/4-c/8), w*c*(L-c/2)/L
    P, d = AXLES[kind]; X = [0]+list(itertools.accumulate(d))
    P, X = np.array(P, float), np.array(X, float); M = V = 0; step = max(L/400, .01)
    for Q, Y in ((P, X), (P[::-1], X[-1]-X[::-1])):
        s = np.arange(-Y[-1], L+step/2, step); z = s[:, None]+Y[None, :]; on = (z >= -1e-9) & (z <= L+1e-9); R = (Q*(L-z)/L*on).sum(1); V = max(V, R.max(), (Q*z/L*on).sum(1).max())
        for i in range(len(Y)): x = z[:, i]; m = R*x-(Q*(x[:, None]-z)*(on & (z < x[:, None]))).sum(1); m[(x < 0) | (x > L)] = 0; M = max(M, m.max())
        for k in range(len(Y)):                                                                      # the exact end shear: an axle just on the support
            z0 = Y-Y[k]; o = (z0 >= -1e-9) & (z0 <= L); V = max(V, (Q*(L-z0)/L*o).sum())
    return float(M), float(V)

# ------------------------------------------------------------------ braking, wind, temperature, earthquake, settlement
def braking_force(L, cw):
    """cl. 211.2 for a unit of length L: the governing train. Class A 554 kN in 18.8 m, next train 20 m behind; 70R wheeled 1000 kN in 13.4 m, 30 m behind."""
    n = lanes_for(cw); o = {}
    def on(kind, gap):
        """Heaviest load on the unit: first train and the following ones"""
        P, d = AXLES[kind]; X = [0]+list(itertools.accumulate(d)); T = X[-1]; first = 0
        for s in np.arange(-T, L+.05, .05): first = max(first, sum(a for a, x in zip(P, X) if -1e-9 <= s+x <= L+1e-9))
        rest, s = 0, T+gap
        while s < L: rest += sum(a for a, x in zip(P, X) if s+x <= L); s += T+gap
        return first, rest
    for k, gap, m in (('Class A', 20, 1),)+((('Class 70R wheeled', 30, 2),) if n > 1 else ()):
        a, b = on(k, gap); F = .2*a+.1*b
        if n > 2:                                                          # lanes beyond two carry Class A
            aa, bb = on('Class A', 20); F += .05*(n-2)*(aa+bb)
        o[k] = {'first_train_kN': round(a, 1), 'following_kN': round(b, 1), 'braking_kN': round(F, 2)}
    return max(v['braking_kN'] for v in o.values()), o
WINDH = [10, 15, 20, 30, 50, 60, 70, 80, 90, 100]
WIND = {'plain': ([27.8, 29.2, 30.3, 31.4, 33.1, 33.6, 34, 34.4, 34.9, 35.3], [463.7, 512.5, 550.6, 590.2, 659.2, 676.3, 693.6, 711.2, 729, 747]), 'with_obstructions': ([17.8, 19.6, 21, 22.8, 24.9, 25.6, 26.2, 26.9, 27.5, 28.2], [190.5, 230.5, 265.3, 312.2, 373.4, 392.9, 412.8, 433.3, 454.2, 475.6])}
class Wind(Strict):
    girder_groups: Annotated[list[str], Field(min_length=1, max_length=30)]; heading: Annotated[Optional[float], Field(description='Plate deck only: direction of the bridge')] = None; basic_speed: Annotated[float, Field(ge=20, le=60, description='m/s at the site, basic wind speed map of IRC:6')]; terrain: Annotated[Literal['TC1', 'TC2', 'TC3', 'TC4', 'plain', 'with_obstructions'], Field(description=WL.TERRAIN_TEXT)]; height: Annotated[float, Field(gt=0, le=130, description='Top of the deck above the lowest ground or water level, m')]; hills: Annotated[bool, Field(description='Valley with funnelling, or lee side of a hill: speed x 1.2')]
    kind: Annotated[Literal['slab', 'single_beam_or_box', 'beams_or_boxes', 'single_plate_girder', 'plate_girders', 'truss'], Field(description='For the drag factor; truss = Annex C')]; deck_width: Pos; exposed_depth: Annotated[float, Field(gt=0, description='Solid height seen from the side: girder, slab, solid barrier, m')]; depth: Annotated[float, Field(gt=0, description='Of the superstructure for b/d, with a solid barrier, m')]; clear_gap: Annotated[Optional[float], Field(ge=0, description='Between two beams or boxes, m')] = None; girder_spacing: Annotated[Optional[float], Field(gt=0, description='Plate girders, m')] = None
    truss_depth: Annotated[Optional[float], Field(gt=0, description='Truss: overall height, m')] = None; truss_spacing: Annotated[Optional[float], Field(gt=0, description='Truss: between the two trusses, m')] = None; truss_solidity: Annotated[Optional[float], Field(ge=.1, le=.5, description='Truss: solid area / overall area of one truss in elevation, with gussets')] = None; top_chord_groups: Annotated[Optional[list[str]], Field(min_length=2, max_length=2, description='Truss: groups of the two top chords, such as ["T1 Top chord L", "T1 Top chord R"]')] = None
    centroid_height: Annotated[float, Field(description='Middle of the exposed area above the node line, m (minus = below)')]; road_height: Annotated[float, Field(description='Road surface above the node line, m')]; with_live_load: bool; solid_barrier: Annotated[float, Field(ge=0, lt=3, description='Height of a solid barrier above the road, m')] = 0; bridge_span: Annotated[float, Field(gt=0, description='Longest span between supports, m')]
    pier_height: Annotated[Optional[float], Field(gt=0, description='TC1 to TC4: pier cap top to foundation top, m; empty = height')] = None; return_period: Annotated[Optional[Literal[5, 10, 25, 50, 100]], Field(description='TC1 to TC4: years; empty = 100 in service, 10 before the deck is cast')] = None; place: Annotated[Literal['inland', 'cyclone_coast', 'offshore'], Field(description='TC1 to TC4: cyclone_coast = within 60 km of a coast with cyclones (factor 1.3 from 50 m/s on)')] = 'inland'; wind_angle: Annotated[Optional[float], Field(ge=0, le=60, description='TC1 to TC4, spans above 40 m or piers above 20 m: degrees from square to the bridge; empty = largest force across together with the largest along')] = None
    stage: Annotated[Literal['service', 'before_deck'], Field(description='TC1 to TC4: before_deck = bare girders during erection, as cases of the type construction stage')] = 'service'; girder: Annotated[Literal['concrete_i', 'box', 'rolled_i', 'round'], Field(description='Bare girders of the stage before_deck')] = 'concrete_i'; face_angle: Annotated[float, Field(ge=0, le=60, description='Lean of the windward face from the vertical, degrees: less drag')] = 0; camber: Annotated[float, Field(ge=0, le=10, description='Cross fall of the deck, degrees: more drag')] = 0; foot_bridge: bool = False
SOLID = [.1, .2, .3, .4, .5]; CTRUSS = [1.9, 1.8, 1.7, 1.7, 1.6]; SHIELD = {1: [1, .9, .8, .6, .45], 2: [1, .9, .8, .65, .5], 3: [1, .95, .8, .7, .55], 4: [1, .95, .85, .7, .6], 5: [1, .95, .85, .75, .65], 6: [1, .95, .9, .8, .7]}
def truss_drag(phi, ratio):
    """(CD of the windward truss, shielding factor of the leeward one), Tables C-1 (built-up sections) and C-2"""
    return float(np.interp(phi, SOLID, CTRUSS)), float(np.interp(ratio, list(SHIELD), [np.interp(phi, SOLID, v) for v in SHIELD.values()]))
def drag(q):
    """Old clause 209.3.3"""
    if q.kind == 'truss': return 1.1                                                                  # the deck itself, C-1.3
    b = q.deck_width/q.depth; one = float(np.interp(b, [2, 6], [1.5, 1.3]))
    if q.kind == 'slab':
        if b < 10: raise MidasError('Slab with b/d = %.1f: IRC:6 gives the drag factor 1.1 only for b/d of 10 or more. Use kind single_beam_or_box.' % b)
        return 1.1
    if q.kind == 'single_beam_or_box': return one
    if q.kind == 'single_plate_girder': return 2.2
    if q.kind == 'plate_girders':
        if not q.girder_spacing: raise MidasError('Plate girders need girder_spacing.')
        return min(4, 2*(1+q.girder_spacing/20/q.depth))
    if q.clear_gap is None: raise MidasError('Beams or boxes need clear_gap.')
    if q.clear_gap/q.depth > 7: raise MidasError('Clear gap / depth is above 7: IRC:6 cl. 209.3.3 gives no factor for this.')
    return 1.5*one
def wind(p, q):
    old = q.terrain in WL.OLD; T = q.kind == 'truss'; bare = q.stage == 'before_deck'
    need = [k for k in ('truss_depth', 'truss_spacing', 'truss_solidity', 'top_chord_groups') if (getattr(q, k) is None) == T]
    if need: raise MidasError(('A truss needs ' if T else 'Only for kind truss: ')+', '.join(need))
    if bare and (old or T or q.with_live_load): raise MidasError('before_deck is for bare girders by Amendment 10: terrain TC1 to TC4, no truss, with_live_load=false.')
    d = Deck(p, q.girder_groups, q.heading); L = d.length; ecc = 0; cut = 1.0
    if old:
        if q.bridge_span > 150: raise MidasError('Spans above 150 m need a dynamic wind study (cl. 209.3.3).')
        V, P = WIND[q.terrain]; k = (q.basic_speed/33)**2*(1.2 if q.hills else 1)/1000; Pz = float(np.interp(q.height, WINDH, P))*k; Vz = float(np.interp(q.height, WINDH, V))*q.basic_speed/33; CD = CDL = drag(q); pd = pl = Pz*2; cl = .75; fit = 1.0; way = wayl = .5 if T else .25; wayl = .25; o = {'pressure_kN_m2': round(Pz, 4), 'speed_at_deck_m_s': round(Vz, 2)}
        p.warn.append('OLD RULE: Table 12 of IRC:6-2017 was replaced by Amendment 10 on 1 October 2026. For a new design use terrain TC1 to TC4.')
    else:
        years = q.return_period or (10 if bare else 100); wide = WL.both_columns(q.bridge_span, q.pier_height or q.height); s = WL.site(q.basic_speed, q.terrain, q.height, years, q.hills, q.place); Vz = s['speed_m_s']; pd, how = WL.force_pressure(s, q.terrain, wide); high = 1.5 if q.foot_bridge else 3.0; s2 = WL.site(q.basic_speed, q.terrain, q.height+high, years, q.hills, q.place); pl = WL.force_pressure(s2, q.terrain, wide)[0]/1000; pd /= 1000; cl = WL.CL; ecc = q.deck_width/4; fit, way = WL.along(T, wide, q.wind_angle); wayl = WL.along(False, wide, q.wind_angle)[1]
        f = lambda depth: 1.1 if T else WL.drag(q.kind, q.deck_width, depth, bare, q.girder, q.clear_gap, q.girder_spacing, len(q.girder_groups), q.face_angle, q.camber)
        CD = f(q.depth); CDL = f(max(q.depth, high)) if q.with_live_load else CD; o = {'pressure_kN_m2': round(pd, 4), 'speed_at_deck_m_s': round(Vz, 2), 'pressure_from': how, 'return_period_years': years, 'factors': {k: round(s[k], 3) for k in ('k1', 'k2', 'k3', 'k4')}, 'across_share': round(fit, 3), 'along_share': round(way, 3)}
        if q.foot_bridge and q.bridge_span > 60: raise MidasError('Foot bridges above 60 m need a dynamic wind study (cl. 209.1).')
        p.notes.append('IRC:6 cl. 209 of Amendment 10: Vz = Vb k1 k2 k3 k4, p = 0.6 Vz2, height = top of the deck%s.' % (', live load at its own top 3 m above the road' if q.with_live_load else ''))
        if wide and q.wind_angle is None: p.notes.append('Span above 40 m or pier above 20 m: the largest force across (Table 6, 0 degrees) is put on together with the largest one along (60 degrees), which is on the safe side. Give wind_angle for one direction.')
    many = q.with_live_load and not old and Vz > WL.LIVE_LIMIT
    if many: cut = (WL.LIVE_LIMIT/Vz)**2
    if T: top = Deck(p, q.top_chord_groups); c1, sh = truss_drag(q.truss_solidity, q.truss_spacing/q.truss_depth); o.update(truss_drag_windward=round(c1, 3), shielding_leeward=round(sh, 3)); p.notes.append('Truss wind after Annex C: windward and leeward truss and the deck each with its own drag factor (1.45 for the live load). Half of the force on the trusses is on the top chords, the other half and the deck at deck level; the overlap of deck and truss is not deducted, which is on the safe side.')
    name = lambda tag, x: 'Wind%s %s' % (tag, x); typ = 'CS' if bare else 'W'
    def put(tag, press, CD, text):
        ft = press*q.exposed_depth*CD
        if not old and q.foot_bridge: ft = max(ft, WL.least_foot_bridge(q.terrain)/1000*q.exposed_depth)
        fv = press*q.deck_width*cl; tw = press*c1*(1+sh)*q.truss_solidity*q.truss_depth if T else 0
        for c, w, k in ((name(tag, 'across'), 'across', fit), (name(tag, 'along'), 'along', way)):
            c = p.case(c, typ, 'IRC:6 cl. 209, '+text, True); g = p.group('LDGR', c); d.push(c, k*ft*L, w, q.centroid_height, g, couple=T)
            if T: d.push(c, k*tw*L/2, w, 0, g); top.push(c, k*tw*L/2, w, 0, g)
        c = p.case(name(tag, 'vertical'), typ, 'IRC:6 cl. 209, up, '+text, True); g = p.group('LDGR', c); half = q.deck_width/2; up = -d.down(c, -half, half, -fv/q.deck_width, g, 0 if T or not d.beams else -ecc)
        if ecc and (T or not d.beams): d.roll(c, -fv*L*ecc, g)
        r = {'drag_factor': round(CD, 3), 'across_kN_per_m': round(fit*(ft+tw), 3), 'along_kN_per_m': round(way*(ft+tw), 3), 'vertical_kN_per_m': round(fv, 3), 'vertical_total_kN': round(up, 2)}
        return dict(r, on_both_trusses_kN_per_m=round(tw, 3)) if T else r
    if many: o['without_live_load'] = put(' NoLL', pd, CD, 'no live load'); p.warn.append('Wind speed at the deck %.1f m/s is above 36 m/s: no live load may stand on the bridge then (cl. 209.5.2.4). So there are two sets: "Wind NoLL ..." with the full speed for combinations without traffic, and "Wind ..." reduced to 36 m/s at the deck for those with traffic. midas_irc_combinations keeps them apart.' % Vz)
    o.update(put(' bare' if bare else '', pd*cut, CDL, 'bare girders' if bare else 'with live load, 36 m/s at the deck' if many else 'wind')); o['length_m'] = round(L, 3)
    if q.with_live_load:
        if old and Vz > 36: p.warn.append('Wind speed at the deck %.1f m/s is above 36 m/s: no live load together with wind (cl. 209.3.7), so no wind on vehicles was made.' % Vz)
        else:
            h = 1.5 if q.foot_bridge else 3; wl = pl*cut*max(0, h-q.solid_barrier)*(1.45 if T else 1.2); o['on_live_load_kN_per_m'] = round(wl, 3)
            for c, w, F in (('Wind LL across', 'across', fit*wl), ('Wind LL along', 'along', wayl*wl)): c = p.case(c, 'WL', 'IRC:6 cl. 209, on live load', True); d.push(c, F*L, w, q.road_height+h/2, p.group('LDGR', c), couple=T)
            p.notes.append('The cases Wind LL act only together with traffic; midas_irc_combinations leaves them out of the combinations without traffic.')
    elif not bare and not old and Vz > WL.LIVE_LIMIT: p.warn.append('Wind speed at the deck %.1f m/s is above 36 m/s: no live load may act with this wind (cl. 209.5.2.4). Use with_live_load=true to get a second set of cases for 36 m/s.' % Vz)
    if bare: p.notes.append('Wind on the bare girders is of the type construction stage load, so it stays out of the load combinations: use it in the erection stage. Stability of a single girder before the diaphragms are cast needs its own check.')
    p.info['wind'] = o; p.notes.append('Sway wind is shared equally by the girders; its height is put on '+('as up and down loads' if T else 'as the eccentricity of the beam loads, measured from the offset point (deck top)' if d.beams else 'as pressure up and down')+'. Wind vertical is upward%s; combinations use both signs.' % (' and stands a quarter of the deck width off the centre, on the windward side: on a deck that is not symmetrical look at the mirrored girder too' if ecc else ''))
class Temperature(Strict):
    max_shade: Annotated[float, Field(ge=-20, le=55, description='IRC:6 Annex F for the site, C')]; min_shade: Annotated[float, Field(ge=-50, le=40)]; metal: Annotated[bool, Field(description='Steel structure; false for concrete and for steel with a concrete deck')]; snowbound: Annotated[bool, Field(description='Metal in snowbound areas without shade temperatures: +50 and -35 C')] = False; groups: Annotated[Optional[list[str]], Field(description='Structure groups; empty = whole model (system temperature)')] = None
def bridge_temperature(tmax, tmin, metal, snowbound=False):
    """cl. 215.2 of Amendment 6: (lowest, highest, mean setting temperature, its scatter, rise, fall)"""
    lo, hi = ((-35, 50) if snowbound else (tmin-10, tmax+15)) if metal else (tmin, tmax+4); m = (lo+hi)/2 if metal and snowbound else (tmax+tmin)/2; t = 10 if (hi-lo if metal and snowbound else tmax-tmin) > 20 else 5; return lo, hi, m, t, hi-(m-t), m+t-lo
def uniform(p, q):
    p.unit()
    if q.max_shade <= q.min_shade: raise MidasError('max_shade must be above min_shade.')
    lo, hi, m, t, up, dn = bridge_temperature(q.max_shade, q.min_shade, q.metal, q.snowbound); dn = -dn
    p.notes.append('Bridge temperature %g to %g C, closed at %.1f C -/+ %d C (cl. 215.2 and Table 15 of Amendment 6): rise from the lower, fall from the upper closing temperature.' % (lo, hi, m, t))
    for c, v in (('Temp rise', up), ('Temp fall', dn)):
        c = p.case(c, 'T', 'IRC:6 cl. 215.2', True); g = p.group('LDGR', c)
        if q.groups:
            from bridge import lookup
            for e in sorted({e for n in q.groups for e in p.now('GRUP')[str(lookup(p, 'GRUP', 'NAME', n))].get('E_LIST') or []}): p.item('ETMP', e, {'LCNAME': c, 'GROUP_NAME': g, 'TEMP': r6(v)})
        else: p.add('STMP', {'TEMPER': r6(v), 'LCNAME': c, 'GROUP_NAME': g})
    p.info['uniform_change_C'] = {'rise': r6(up), 'fall': r6(dn)}
TH = [.2, .4, .6, .8, 1.0, 1.5]                                                       # Table 15A: surfacing 50 mm, 100 mm; rows by depth
T15A = {50: ([[13.2, 4.9, .3], [17.2, 4.6, 1.4], [17.6, 4, 1.8], [17.8, 4, 2.1], [17.8, 4, 2.1], [17.8, 4, 2.1]], [[-3.1, -1, -.2, -1.2], [-6.4, -2.3, -.6, -3.2], [-8.7, -2.7, -1.2, -4.9], [-9.8, -2.4, -1.2, -5.8], [-10.3, -2.1, -1.2, -6.3], [-10.6, -.7, -.8, -6.6]]),
        100: ([[8.5, 3.5, .5], [12, 3, 1.5], [13, 3, 2], [13.5, 3, 2.5], [13.5, 3, 2.5], [13.5, 3, 2.5]], [[-2, -.5, -.5, -1.5], [-4.5, -1.4, -1, -3.5], [-6.5, -1.8, -1.5, -5], [-7.6, -1.7, -1.5, -6], [-8, -1.5, -1.5, -6.3], [-8.4, -.5, -1, -6.5]])}
T15B = {50: ([18, 20.5], [-4.4, -6.8]), 100: ([13, 16], [-3.5, -5])}
T15C = {0: (30, 16, 6, 3, -8), 20: (27, 15, 9, 5, -6), 40: (24, 14, 8, 4, -6)}
def strips(h, steel=None, surfacing=.05, deck=None, old=False):
    """Fig. 15a, 15b, 15c of Amendment 6: [(depth from top 1, depth 2, T1, T2)] for heating and cooling. steel = slab thickness of a composite deck; deck = steel_box or steel_i for an orthotropic deck; old = Fig. 17a of 2017 for deep concrete"""
    mm = min(max(surfacing*1000, 50), 100); mix = lambda f: f(50)+(f(100)-f(50))*(mm-50)/50
    if deck == 'steel_box':
        t = [float(np.interp(surfacing*1000, [0, 20, 40], [T15C[k][i] for k in (0, 20, 40)])) for i in range(5)]; return [(a, min(b, h), u, u+(v-u)*(min(b, h)-a)/(b-a)) for a, b, u, v in ((0, .1, t[0], t[1]), (.1, .3, t[1], t[2]), (.3, .6, t[2], t[3])) if a < h], [(0, min(.5, h), t[4], t[4]*(1-min(.5, h)/.5))]
    if deck == 'steel_i': return [(0, min(.5, h), 21, 21*(1-min(.5, h)/.5))], [(0, min(.1, h), -5, 0)]
    if steel is not None:
        if not .2 <= steel <= .3: raise MidasError('Fig. 15b of IRC:6 is for slabs of 0.2 to 0.3 m.')
        a, b = (mix(lambda k: float(np.interp(steel, [.2, .3], T15B[k][i]))) for i in (0, 1)); h1 = .6*steel; z = steel+.4; e = min(z, h)
        return [(0, h1, a, 4), (h1, e, 4, 4*(z-e)/(z-h1))], [(0, h1, b, 0), (steel, e, 0, -8*(e-steel)/.4)]+([(z, h, -8, -8)] if h > z+1e-9 else [])
    P, N = ([mix(lambda k: float(np.interp(h, TH, [r[i] for r in T15A[k][j]]))) for i in range(3+j)] for j in (0, 1))
    a = min(.3*h, .15); b = min(max(.3*h, .10), .25); c = min(.3*h, .10+mm/1000, h-a-b); u = min(.2*h, .25); v = min(max(.25*h, .20), h/2-u)
    if old: P, N = [17.8, 4, 2.1], [-10.6, -.7, -.8, -6.6]; v = min(.25*h, .25)
    return [(0, a, P[0], P[1]), (a, a+b, P[1], 0), (h-c, h, 0, P[2])], [(0, u, N[0], N[1]), (u, u+v, N[1], 0), (h-u-v, h-u, 0, N[2]), (h-u, h, N[2], N[3])]
def width_at(rings, y):
    """Width of the concrete at the level y: outer outline less the holes"""
    o = 0
    for sign, P in rings:
        X = sorted(a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1]) for a, b in zip(P, P[1:]+P[:1]) if (a[1] > y) != (b[1] > y)); o += sign*sum(X[1::2])-sign*sum(X[::2])
    return o
def curvature(rings, strips_, alpha, n=4000):
    """Free bending of an outline under temperature strips (records of BTMP, depths from the top), 1/m; above 0 = the middle of a simple span goes up"""
    top = max(y for s, P in rings if s > 0 for _, y in P); h = top-min(y for s, P in rings if s > 0 for _, y in P); d = (np.arange(n)+.5)*h/n; b = np.array([width_at(rings, top-x) for x in d]); c = (b*d).sum()/b.sum(); m = 0
    for q in strips_: a, z = q['VAL_H1'], q['VAL_H2']; x = a+(np.arange(200)+.5)*(z-a)/200; m += ((q['VAL_T1']+(q['VAL_T2']-q['VAL_T1'])*(x-a)/(z-a))*(c-x)).sum()*(z-a)/200*q['VAL_B']
    return alpha*m/(b*(d-c)**2).sum()/(h/n)
SLOTS = 20                                                                          # places for strips in one record of a Civil NX file
def banded(st, rings):
    """Strips with their own width: cut where the outline changes, and with a strip of zero degrees between the warm ones. [(depth 1, depth 2, T1, T2, width)]"""
    top = max(y for s, P in rings if s > 0 for _, y in P); L = sorted({r6(top-y) for _, P in rings for _, y in P}); o = []; last = 0
    for a, z, t, u in st:
        if a-last > 1e-6: o.append((last, a, 0, 0, max(width_at(rings, top-(last+a)/2), .001)))
        for parts_ in (4, 2, 1):
            c = [a]+[x for x in L if a+1e-4 < x < z-1e-4]+[z]; q = []
            for c1, c2 in zip(c, c[1:]):
                w1, w2 = width_at(rings, top-c1-1e-6), width_at(rings, top-c2+1e-6); n = parts_ if abs(w1-w2) > 1e-4 else 1; q += [(c1+(c2-c1)*i/n, c1+(c2-c1)*(i+1)/n) for i in range(n)]
            if len(q) <= 6: break
        T = lambda d: t+(u-t)*(d-a)/(z-a); o += [(c1, c2, T(c1), T(c2), width_at(rings, top-(c1+c2)/2)) for c1, c2 in q]; last = z
    if len(o) > SLOTS: raise MidasError('The outline of the section needs %d temperature strips; MIDAS has %d. Give width, or use equal linear gradients.' % (len(o), SLOTS))
    return o
def joined(st):
    """The strips with one of zero degrees in each gap"""
    o = []; last = 0
    for a, z, t, u in st:
        if a-last > 1e-6: o.append((last, a, 0, 0))
        o.append((a, z, t, u)); last = z
    return o
def girder_and_slab(s):
    """(rings of the slab and the girder below it, depth) of a Composite-I section, or None. The slab width is divided by E girder / E slab; a tapered section gets the mean of its ends"""
    q = checks.outlines(s)
    if not q or not q[1][0]: return None
    P = [tuple(sum(R[i][k] for R in q[0])/len(q[0]) for k in (0, 1)) for i in range(len(q[0][0]))]; w, t, h = q[1]; w = w/float(s['SECT_BEFORE'].get('MATL_ELAST') or 1); b = max(y for y, z in P if z == 0); o = [(1, [(-w/2, 0), (-w/2, -t), (w/2, -t), (w/2, 0)]), (1, [(y, z-t-h) for y, z in P])]+([(1, [(-b, -t), (-b, -t-h), (b, -t-h), (b, -t)])] if h else [])
    return o, t+h-min(z for _, z in P)
def gradient(p, groups, depth, steel, width, surfacing=.05, deck=None):
    p.unit(); from bridge import lookup, shape
    E = sorted({e for n in groups for e in p.now('GRUP')[str(lookup(p, 'GRUP', 'NAME', n))].get('E_LIST') or []}); T = p.now('ELEM'); S = p.now('SECT'); C = [(p.case(c, 'TPG', 'IRC:6 cl. 215.3'), i) for i, c in enumerate(('Temp gradient +', 'Temp gradient -'))]; seen = {}
    if any(T[str(e)]['TYPE'] != 'BEAM' for e in E): raise MidasError('The gradient over the depth is for beam elements. For plates use a linear gradient (GTMP) after deciding on an equal linear one.')
    for c, _ in C: p.group('LDGR', c)
    for e in E:
        k = T[str(e)]['SECT']; s = S[str(k)]; b = s.get('SECT_BEFORE') or {}; v = (b.get('SECT_I') or {}).get('vSIZE') or []; outline = b.get('SHAPE') == 'VALU'; psc = s.get('SECTTYPE') in ('PSC', 'COMPOSITE') and not outline          # MIDAS works the strips out of the section for PSC and composite sections, "except for Value type PSC sections" (manual, Beam Section Temperatures); those take the General form
        if k not in seen:
            cut = girder_and_slab(s); psc = psc or bool(cut); h = depth or (cut[1] if cut else v[0] if s.get('SECTTYPE') in ('PSC', 'DBUSER') and v else None)
            if h is None: raise MidasError('Section %s: the depth is not known. Give depth.' % s.get('SECT_NAME'))
            if b.get('SHAPE') == 'SB' and not width: B = v[1]
            elif width: B = width
            elif psc or outline: B = 0
            else: raise MidasError('Section %s is not a PSC, composite or rectangular one. MIDAS needs one width for the strips: give width, or work out equal linear gradients.' % s.get('SECT_NAME'))
            I = b.get('SECT_I') or {}; rings = [(s_, [(float(v_['X']), float(v_['Y'])) for v_ in q['VERTEX']]) for s_, key in ((1, 'OUTER_POLYGON'), (-1, 'INNER_POLYGON')) for q in I.get(key) or []] if outline else []; st = strips(h, steel, surfacing, deck); own = None
            if rings and not width and abs(max(y for _, P in rings for _, y in P)-min(y for _, P in rings for _, y in P)-h) < 1e-4: own = [banded(x, rings) for x in st]
            if outline and not (own or B): raise MidasError('Section %s is given by its outline, and its width could not be read at every depth (is depth the height of the outline?). Give width.' % s.get('SECT_NAME'))
            if psc and not B: st = [joined(x) for x in st]                   # width from the section, strips without a gap: as in the files that ran
            seen[k] = st, B, psc, h, own
        (st, B, psc, h, own) = seen[k]
        for c, i in C:
            R = [dict({'TYPE': 'ELEMENT', 'VAL_B': r6(B), 'VAL_H1': r6(a), 'VAL_H2': r6(z), 'VAL_T1': r6(t), 'VAL_T2': r6(u)}, **({'REF': 0, 'OPT_B': int(B > 0), 'OPT_H1': 3, 'OPT_H2': 3} if psc else {})) for a, z, t, u, B in (own[i] if own else [(*x, B) for x in st[i]])]; p.item('BTMP', e, {'LCNAME': c, 'GROUP_NAME': c, 'DIR': 'LZ', 'REF': 'Top', 'NUM': len(R), 'bPSC': psc, 'vSECTTMP': R})
    p.info['gradient'] = {str(S[str(k)].get('SECT_NAME')): {'depth': h, 'heating [from, to, T1, T2]': st[0], 'cooling': st[1]} for k, (st, B, psc, h, own) in seen.items()}; p.notes.append('Strips of %s of IRC:6-2017 (Amendment 6) for %g mm surfacing, measured from the top of the section.' % ('Fig. 15b and Table 15B (steel with concrete slab)' if steel is not None else 'Fig. 15c and Table 15C (steel deck)' if deck else 'Fig. 15a and Table 15A (concrete)', surfacing*1000))

class Seismic(Strict):
    zone: Literal['II', 'III', 'IV', 'V']; importance: Annotated[Literal[1.0, 1.2, 1.5], Field(description='Table 19')]; soil: Literal['rock', 'medium', 'soft']; damping: Annotated[Literal[2, 5, 10], Field(description='Percent, Table 18: 2 PSC and steel, 5 RCC')]; heading: Annotated[float, Field(description='Direction of the bridge, degrees from global X')] = 0; vertical: bool = True
    method: Annotated[Literal['static_coefficient', 'response_spectrum'], Field(description='static_coefficient: forces on the nodes. response_spectrum: spectrum, masses, modes, cases')]; period: Annotated[Optional[float], Field(gt=0, description='Static: fundamental period in s; empty = Sa/g 2.5 as allowed for small bridges')] = None
    mass_cases: Annotated[dict[str, float], Field(min_length=1, description='Static load cases that make the mass, with factor, such as {"B1 Self weight": 1, "B1 Slab": 1, "Wearing coat": 1}')]; modes: Annotated[int, Field(ge=3, le=500)] = 30
ZONE = {'II': .10, 'III': .16, 'IV': .24, 'V': .36}; SOIL = {'rock': (.40, 1.0), 'medium': (.55, 1.36), 'soft': (.67, 1.67)}; DAMP = {2: 1.4, 5: 1.0, 10: .8}
def sag(T, soil): c, k = SOIL[soil]; return 1+15*T if T <= .1 else 2.5 if T <= c else k/min(T, 4)
def seismic(p, q):
    p.unit(); f = DAMP[q.damping]; A = ZONE[q.zone]/2*q.importance*f; M = checks.Model(p.m); L = checks.loads(M); miss = [c for c in q.mass_cases if c not in L]
    if miss: raise MidasError('No loads in the case %s. Cases with loads: %s' % (', '.join(miss), ', '.join(map(str, L))))
    cut = {c: dict(L[c]['left_out']) for c in q.mass_cases if L[c]['left_out']}
    if cut: raise MidasError('The mass is not known in full: %s' % cut)
    W = -sum(k*L[c]['F'][2] for c, k in q.mass_cases.items()); h = math.radians(q.heading); dirs = [('EQ long', math.cos(h), math.sin(h), 0, 1), ('EQ trans', -math.sin(h), math.cos(h), 0, 1)]+([('EQ vert', 0, 0, 1, 2/3)] if q.vertical else [])
    p.info['seismic'] = o = {'Z': ZONE[q.zone], 'I': q.importance, 'damping_factor': f, 'mass_weight_kN': round(W, 2)}; p.notes += ['R is not in these forces (R = 1). Divide the forces in the substructure by R of Table 20 (RCC single column 3, frame column 4, wall across 1) in the member design; bearings and connections use R = 1.', 'Vertical earthquake: two thirds of the horizontal one.', '20 % live load acts only across the traffic (cl. 218.5.2). It is not in these cases: add it by hand if it matters.']
    if q.method == 'static_coefficient':
        s = 2.5 if q.period is None else sag(q.period, q.soil); Ah = A*s; o.update(Sa_g=round(s, 4), Ah=round(Ah, 5)); N = masses(M, q.mass_cases)
        if abs(sum(N.values())-W) > .005*max(W, 1): raise MidasError('The weights on the nodes (%.1f kN) are not the load of the cases (%.1f kN).' % (sum(N.values()), W))
        for c, x, y, z, k in dirs:
            c = p.case(c, 'E', 'IRC:6 cl. 218.5, Ah=%.4f' % (Ah*k), True); g = p.group('LDGR', c); F = Ah*k
            for n, w in N.items():
                if abs(w) > 1e-9: p.item('CNLD', n, dict({'LCNAME': c, 'GROUP_NAME': g}, **{a: r6(F*w*v) for a, v in (('FX', x), ('FY', y), ('FZ', z), ('MX', 0), ('MY', 0), ('MZ', 0))}))
            o[c+'_total_kN'] = round(F*W, 2)
        p.notes.append('The forces act at the nodes: mass above or below the node line gives no extra moment.'); return
    T = [0, .05, .1]+[SOIL[q.soil][0]]+[round(x, 2) for x in (.8, 1, 1.2, 1.5, 1.75, 2, 2.5, 3, 3.5, 4, 6)]; fn = 'IRC6 %s %s' % (q.zone, q.soil); p.named('SPFC', 'NAME', fn, {'iTYPE': 1, 'iMETHOD': 0, 'SCALE': 1, 'GRAV': 9.806, 'DRATIO': q.damping/100, 'DESC': 'Z/2.I.Sa/g x damping factor %g' % f, 'aFUNC': [{'PERIOD': t, 'VALUE': round(A*sag(t, q.soil), 5)} for t in T]})
    for c, x, y, z, k in dirs: p.named('SPLC', 'NAME', c, {'DIR': 'Z' if z else 'XY', 'ANGLE': 0 if z else round(q.heading+(90 if 'trans' in c else 0), 4), 'SCALE': round(k, 4), 'PMFT': 1, 'bDAMP': False, 'INTERP': 'LINEAR', 'DESC': 'IRC:6 cl. 218', 'COMTYPE': 'CQC', 'bADDSIGN': False, 'iSIGNTYPE': 0, 'bMODE': False, 'aFUNCNAME': [fn]})
    if p.have('EIGV'): p.warn.append('The eigenvalue settings of the model were kept.')
    else: p.add('EIGV', {'TYPE': 'LANCZOS', 'iFREQ': q.modes, 'bMINMAX': False, 'FRMIN': 0, 'FRMAX': 0, 'bSTRUM': False}, 1)
    mass_from(p, M, L, q.mass_cases)
    o['spectrum'] = fn; p.notes += ['The spectrum has Z/2, I and the damping factor in it; the case factor is 1 (vertical 2/3).', 'After the analysis check that the modes hold at least 90 % of the mass in every direction (midas_analysis_results, eigenvalue).', 'MIDAS counts beam loads as mass; self weight comes from the sections.']
def mass_from(p, M, L, cases):
    """Tells MIDAS to take these load cases as mass"""
    self_ = {r.get('LCNAME') for r in M['BODF'].values()} & set(cases); other = {c: k for c, k in cases.items() if c not in self_ or any(t != 'self weight' for t in L[c]['kinds'])}
    if any(cases[c] != 1 for c in self_): raise MidasError('Self weight goes into the mass with factor 1 only.')
    st = next(iter(p.have('STYP').values()), None)
    if st is None: raise MidasError('The structure type (STYP) could not be read.')
    r = dict(st, GRAV=st.get('GRAV') or 9.806)
    if self_: r.update(bSELFWEIGHT=True, SMASS=1)
    p.change('STYP', next(iter(p.have('STYP'))), r)
    if other:
        if p.have('LTOM'): p.warn.append('Loads to masses were in the model; they are replaced.')
        (p.change if p.have('LTOM') else lambda t, i, r: p.add(t, r, i))('LTOM', next(iter(p.have('LTOM')), 1), {'DIR': 'XYZ', 'bNODAL': True, 'bBEAM': True, 'bFLOOR': True, 'bPRES': True, 'GRAV': 9.806, 'vLC': [{'LCNAME': c, 'FACTOR': k} for c, k in other.items()]})
def masses(M, cases):
    """Weight on every node from the vertical loads of the cases: each load goes to the nodes of its element"""
    N = {}; E = M.good()
    def two(n1, n2, a, b, F, c): t = float(np.clip((c-a)@(b-a)/((b-a)@(b-a)), 0, 1)); N[n1] = N.get(n1, 0)+F*(1-t); N[n2] = N.get(n2, 0)+F*t
    for t in ('CNLD', 'BMLD', 'PRES'):
        for k, r in M[t].items():
            T = {**M.T, 'CNLD': {}, 'BMLD': {}, 'PRES': {}, 'BODF': {}, 'ETMP': {}, 'STMP': {}, 'GTMP': {}, 'BTMP': {}, 'NTMP': {}, 'TDPL': {}, 'SDSP': {}, t: {k: {'ITEMS': [x for x in r.get('ITEMS') or [] if x.get('LCNAME') in cases]}}}
            m = object.__new__(checks.Model); m.m = M.m; m.T = T; m.X = M.X; m.E = {int(k): M.E[int(k)]} if t != 'CNLD' and int(k) in M.E else {}
            for c, q in checks.loads(m).items():
                F = -q['F'][2]*cases[c]
                if abs(F) < 1e-12: continue
                if t == 'CNLD': N[int(k)] = N.get(int(k), 0)+F; continue
                n = M.nodes(E[int(k)]); P = M.points(E[int(k)])
                if len(n) == 2: at = P[0]+(P[1]-P[0])*frac(q, P); two(n[0], n[1], P[0], P[1], F, at)
                else:
                    for x in n: N[x] = N.get(x, 0)+F/len(n)
    b = [r for r in M['BODF'].values() if r.get('LCNAME') in cases]
    if b:
        d = {k: next((float(x['DEN']) for x in r.get('PARAM') or [] if x.get('P_TYPE') == 2 and x.get('DEN') is not None), None) for k, r in M['MATL'].items()}
        for r in b:
            f = -float((r.get('FV') or [0, 0, -1])[2])*cases[r['LCNAME']]
            for i, v, c in checks.volumes(M):
                n = M.nodes(E[i]); w = v*d[str(E[i]['MATL'])]*f
                for x in n: N[x] = N.get(x, 0)+w/len(n)
    return N
def frac(q, P):
    """Where along the element the vertical load acts (0 to 1), from its force and moment"""
    d = P[1]-P[0]; k = 0 if abs(d[0]) >= abs(d[1]) else 1
    if abs(d[k]) < 1e-9 or abs(q['F'][2]) < 1e-12 or np.linalg.norm(q['F'][:2]) > 1e-9: return .5
    x = (-q['M'][1] if k == 0 else q['M'][0])/q['F'][2]; return (x-P[0][k])/d[k]
class Support(Strict): name: Annotated[str, Field(min_length=1, max_length=16)]; nodes: Annotated[list[int], Field(min_length=1)]; settlement: Annotated[float, Field(gt=0, le=.2, description='m, downward')]
def settlement(p, L, least, most):
    p.unit(); X = p.now('CONS'); names = []
    for s in L:
        bad = [n for n in s.nodes if str(n) not in X or str((X[str(n)].get('ITEMS') or [{}])[0].get('CONSTRAINT', ''))[2:3] != '1']
        if bad: raise MidasError('%s: node %s has no vertical support. A settlement needs supported nodes.' % (s.name, bad))
        if any(r.get('NAME') == s.name for r in p.now('SMPT').values()): raise MidasError('Settlement group "%s" is in the model already.' % s.name)
        p.add('SMPT', {'NAME': s.name, 'SETTLE': -s.settlement, 'ITEMS': s.nodes}); names.append(s.name)
    if not 1 <= least <= most <= len(L): raise MidasError('least and most must lie between 1 and the number of supports (%d).' % len(L))
    p.add('SMLC', {'NAME': 'Settlement', 'DESC': '%d to %d supports together' % (least, most), 'FACTOR': 1, 'MIN': least, 'MAX': most, 'ST_GROUPS': names}); p.notes.append('MIDAS finds the worst set of %d to %d settling supports. A simple span feels no force from this.' % (least, most))
