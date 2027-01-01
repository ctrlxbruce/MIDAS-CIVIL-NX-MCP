"""Structures that are no girder bridges: buildings, sheds, box culverts, tanks, cable-stayed bridges and free frames. Records for a plan, units kN, m.
The list of what a general tool set needs was checked against the MIT library midas_civil of MIDASIT; the code here is new."""
import math
from typing import Annotated, Literal, Optional, Union
import numpy as np
from pydantic import Field, model_validator
import bridge as b
from core import Strict
from midas_client import MidasError
from steel import Member, Mat
Pos, Zero = b.Pos, b.Zero; Name = Annotated[str, Field(min_length=1, max_length=8, pattern=r'^[\w -]+$', description='Starts the name of every group')]; Case = Annotated[str, Field(min_length=1, max_length=20, description='Load case')]
Kind = Annotated[str, Field(pattern=r'^[A-Z]{1,5}$', description='MIDAS type of the load case: D, DC, DW dead; L live; LR roof live; W wind; E earthquake; EH, EV earth; WA water; USER')]
r6 = lambda v: round(float(v), 6)+0.0
FIX = {'fixed': '1111110', 'pinned': '1110000'}

class Grid(b.Build):
    """Build that uses a node again when a point lies on one that it made"""
    def __init__(s, p): super().__init__(p); s.X = {}; s.used = {}
    def at(s, P):
        k = tuple(round(float(c), 4)+0.0 for c in P)
        if k not in s.X: s.X[k] = s.node(P)
        return s.X[k]
    def of(s, m):
        if id(m) not in s.used: s.used[id(m)] = (b.mat(s.p, m.material), b.sec(s.p, m.section)[0], m.angle)
        return s.used[id(m)]
    def bar(s, P, Q, m, group, n=1, truss=False):
        """Member from point to point in n pieces. Returns (elements, nodes)"""
        P, Q = np.array(P, float), np.array(Q, float); N = [s.at(P+(Q-P)*i/n) for i in range(n+1)]; t, k, w = s.of(m); E = [s.line(a, c, t, k, group, w) for a, c in zip(N, N[1:])]
        if truss:
            for e in E: s.p.new['ELEM'][str(e)]['TYPE'] = 'TRUSS'
        return E, N
def selfweight(p, case, typ='DC'):
    if p.have('BODF'): p.warn.append('The model has self weight already; none was added.'); return
    p.add('BODF', {'LCNAME': p.case(case, typ, 'Self weight'), 'GROUP_NAME': '', 'FV': [0, 0, -1]})
def share(p, E, case, w, L, group, vary=False, direction='GZ'):
    """Load that changes along a member. w(s) at place s; breaks at the places L. E: elements one after the other"""
    s = 0
    for e in E:
        l = b.length(p, e); a, c = s, s+l; s = c; x = [a]+[v for v in sorted(L) if a+1e-6 < v < c-1e-6]+[c]; W = [w(v) for v in x]
        if max(map(abs, W)) < 1e-9: continue
        for i in range(0, len(x)-1, 3): q = x[i:i+4]; d = [r6((v-a)/l) for v in q]; f = [r6(v) for v in W[i:i+4]]; b.line_load(p, e, case, 0, direction, D=(d+[0]*4)[:4], P=(f+[0]*4)[:4], group=group)
def plate_axis(p, e):
    import checks
    N = p.now('NODE'); return checks.plate_axes([np.array([N[str(n)][c] for c in 'XYZ']) for n in p.now('ELEM')[str(e)]['NODE'] if n])
def press(p, e, case, v, q, group):
    """Pressure on a plate in direction v (unit vector); q: one value or one per corner"""
    d = {0: 'GX', 1: 'GY', 2: 'GZ'}; j = [i for i in range(3) if abs(abs(v[i])-1) < 1e-9]; many = not isinstance(q, (int, float)); r = {'CMD': 'PRES', 'ELEM_TYPE': 'PLATE', 'FACE_EDGE_TYPE': 'FACE', 'OPT_PROJECTION': False, 'LCNAME': case, 'GROUP_NAME': group}
    if j: r['DIRECTION'] = d[j[0]]; k = v[j[0]]
    else: r['DIRECTION'] = 'VECTOR'; r['VECTORS'] = [r6(x) for x in v]; k = 1
    p.item('PRES', e, dict(r, FORCES=[0]+([r6(x*k) for x in q]+[0]*4)[:4] if many else [r6(q*k), 0, 0, 0, 0]))
def ground(p, S, k, sideways, group, plane=False):
    """Soil springs. S: {node: area}; k: kN/m3"""
    p.group('BNGR', group)
    for n, a in S.items(): p.item('NSPR', n, {'TYPE': 'LINEAR', 'F_S': [False]*6, 'SDR': [r6(k*a*sideways), 0 if plane else r6(k*a*sideways), r6(k*a), 0, 0, 0], 'GROUP_NAME': group})
def corners(p, E):
    """Area that belongs to each node of plates"""
    import checks
    N = p.now('NODE'); o = {}
    for e in E:
        n = [x for x in p.now('ELEM')[str(e)]['NODE'] if x]; A = checks.area([np.array([N[str(x)][c] for c in 'XYZ']) for x in n])
        for x in n: o[x] = o.get(x, 0)+A/len(n)
    return o

# ------------------------------------------------------------------ buildings
class AreaLoad(Strict): case: Case; type: Kind; pressure: Annotated[float, Field(gt=0, description='kN/m2, down')]; floors: Annotated[Optional[list[int]], Field(description='1 = first floor above the base. Empty = all')] = None
class WallLoad(Strict): case: Case; type: Kind; line: Annotated[float, Field(gt=0, description='kN per m of beam, down (masonry walls)')]; where: Literal['outer', 'inner', 'all']; floors: Optional[list[int]] = None
class Slab(Strict): thickness: Pos; material: Mat; model: Annotated[Literal['plates', 'load_only'], Field(description='plates: the slab is in the model. load_only: slab weight and floor loads go to the beams')]; span: Annotated[Literal['two_way', 'x', 'y'], Field(description='load_only: direction in which the slab carries')] = 'two_way'
class Tier(Strict): from_storey: Annotated[int, Field(ge=1)]; member: Annotated[Member, Field(description='Angle 0: the depth of the column lies along X')]
class Panel(Strict): start: Annotated[list[int], Field(min_length=2, max_length=2, description='Grid point [i, j], counted from 0')]; end: Annotated[list[int], Field(min_length=2, max_length=2, description='Neighbouring grid point')]; from_storey: Annotated[int, Field(ge=1)] = 1; to_storey: Annotated[int, Field(ge=1)]
class ShearWall(Panel): thickness: Pos; material: Mat
class Brace(Panel): member: Member; shape: Literal['X', 'up', 'down'] = 'X'
class Building(Strict):
    name: Name; x_bays: Annotated[list[Pos], Field(min_length=1, max_length=40, description='m')]; y_bays: Annotated[list[Pos], Field(min_length=1, max_length=40)]; storeys: Annotated[list[Pos], Field(min_length=1, max_length=60, description='Heights from below, m')]
    columns: Annotated[list[Tier], Field(min_length=1, description='First one from storey 1; further ones where the column changes')]; beams_x: Member; beams_y: Member; divisions: Annotated[int, Field(ge=1, le=12, description='Pieces per bay, for beams, slab plates and walls')] = 4; base: Literal['fixed', 'pinned']
    slab: Optional[Slab] = None; walls: Annotated[list[ShearWall], Field(max_length=100)] = []; braces: Annotated[list[Brace], Field(max_length=200)] = []; floor_loads: Annotated[list[AreaLoad], Field(max_length=20)] = []; wall_loads: Annotated[list[WallLoad], Field(max_length=20)] = []
    rigid_floors: Annotated[bool, Field(description='Every floor moves as one stiff plate in plan (rigid link to a node in the middle)')]; storey_table: Annotated[bool, Field(description='Also write the storey table of MIDAS (STOR)')] = False
    @model_validator(mode='after')
    def ok(self):
        n = len(self.storeys)
        if self.columns[0].from_storey != 1 or any(c.from_storey >= d.from_storey for c, d in zip(self.columns, self.columns[1:])) or self.columns[-1].from_storey > n: raise ValueError('columns: the first entry starts at storey 1, the others follow in rising order')
        for w in self.walls+self.braces:
            if sorted(abs(a-c) for a, c in zip(w.start, w.end)) != [0, 1] or not all(0 <= q[0] <= len(self.x_bays) and 0 <= q[1] <= len(self.y_bays) for q in (w.start, w.end)): raise ValueError('walls and braces go between two neighbouring grid points')
            if not w.from_storey <= w.to_storey <= n: raise ValueError('storeys of a wall or brace do not exist')
        if self.floor_loads and not self.slab: raise ValueError('floor_loads need slab')
        for q in self.floor_loads+self.wall_loads:
            if q.floors and not all(1 <= f <= n for f in q.floors): raise ValueError('a floor of a load does not exist')
        return self
def building(p, q):
    p.unit(); g = Grid(p); nm = q.name+' '; X, Y, Z = [[0.0]+[r6(v) for v in np.cumsum(L)] for L in (q.x_bays, q.y_bays, q.storeys)]; d = q.divisions; nx, ny, nz = len(X), len(Y), len(Z)-1; plates = q.slab and q.slab.model == 'plates'; tall = d if q.walls else 1; bx, by, F = {}, {}, {}
    near = {(tuple(c), k) for w in q.walls for c in (w.start, w.end) for k in range(w.from_storey, w.to_storey+1)}
    for k in range(1, nz+1):
        m = [t for t in q.columns if t.from_storey <= k][-1].member
        for i, x in enumerate(X):
            for j, y in enumerate(Y): g.bar((x, y, Z[k-1]), (x, y, Z[k]), m, nm+'Columns', tall if ((i, j), k) in near else 1)
        for j, y in enumerate(Y):
            for i in range(nx-1): bx[i, j, k] = g.bar((X[i], y, Z[k]), (X[i+1], y, Z[k]), q.beams_x, nm+'Beams X', d)[0]
        for i, x in enumerate(X):
            for j in range(ny-1): by[i, j, k] = g.bar((x, Y[j], Z[k]), (x, Y[j+1], Z[k]), q.beams_y, nm+'Beams Y', d)[0]
        if plates:
            t, th = b.mat(p, q.slab.material), b.thick(p, q.slab.thickness)
            for i in range(nx-1):
                for j in range(ny-1):
                    f = lambda u, v: g.at((X[i]+(X[i+1]-X[i])*u/d, Y[j]+(Y[j+1]-Y[j])*v/d, Z[k]))
                    F[i, j, k] = [g.plate([f(u, v), f(u+1, v), f(u+1, v+1), f(u, v+1)], t, th, nm+'Slab') for u in range(d) for v in range(d)]
    for w in q.walls:
        t, th = b.mat(p, w.material), b.thick(p, w.thickness); P, Q = [np.array((X[c[0]], Y[c[1]])) for c in (w.start, w.end)]
        for k in range(w.from_storey, w.to_storey+1):
            f = lambda u, v: g.at((*(P+(Q-P)*u/d), Z[k-1]+(Z[k]-Z[k-1])*v/d)); [g.plate([f(u, v), f(u+1, v), f(u+1, v+1), f(u, v+1)], t, th, nm+'Walls') for u in range(d) for v in range(d)]
    for w in q.braces:
        for k in range(w.from_storey, w.to_storey+1):
            P, Q = [(X[c[0]], Y[c[1]]) for c in (w.start, w.end)]
            if w.shape != 'down': g.bar((*P, Z[k-1]), (*Q, Z[k]), w.member, nm+'Braces', truss=True)
            if w.shape != 'up': g.bar((*P, Z[k]), (*Q, Z[k-1]), w.member, nm+'Braces', truss=True)
    foot = [n for P, n in g.X.items() if P[2] == 0]; [b.support(p, n, FIX[q.base], nm+'Base') for n in foot]; mid = (X[-1]/2, Y[-1]/2); masters = {}
    if q.rigid_floors:
        for k in range(1, nz+1):
            S = [n for P, n in g.X.items() if P[2] == round(Z[k], 4)]; n = g.node((*mid, Z[k])); masters[k] = n; p.group('BNGR', nm+'Floors'); p.item('RIGD', n, {'GROUP_NAME': nm+'Floors', 'DOF': 110001, 'S_NODE': S}); b.support(p, n, '0011100', nm+'Floors'); g.put(nm+'Masters', [n])
    g.done(); selfweight(p, nm+'Self weight'); T = {}
    def area(case, typ, w, floors):
        p.case(case, typ); p.group('LDGR', case); T.setdefault(case, 0)
        for i in range(nx-1):
            for j in range(ny-1):
                lx, ly = X[i+1]-X[i], Y[j+1]-Y[j]
                for k in floors or range(1, nz+1):
                    T[case] += w*lx*ly
                    if plates: [press(p, e, case, (0, 0, 1), -w, case) for e in F[i, j, k]]; continue
                    a = min(lx, ly)/2; way = q.slab.span; tri = lambda l: (lambda s: -w*min(s, l-s, a)); flat = lambda l: (lambda s: -w*l/2); brk = lambda l: sorted({r6(a), r6(l-a)})
                    if way != 'x': [share(p, E, case, tri(lx) if way == 'two_way' else flat(ly), brk(lx) if way == 'two_way' else [], case) for E in (bx[i, j, k], bx[i, j+1, k])]
                    if way != 'y': [share(p, E, case, tri(ly) if way == 'two_way' else flat(lx), brk(ly) if way == 'two_way' else [], case) for E in (by[i, j, k], by[i+1, j, k])]
    if q.slab and not plates: area((nm+'Slab')[:20], 'DC', q.slab.thickness*b.weight_of(p, b.mat(p, q.slab.material)), None)
    for l in q.floor_loads: area(l.case, l.type, l.pressure, l.floors)
    for l in q.wall_loads:
        p.case(l.case, l.type); p.group('LDGR', l.case); T.setdefault(l.case, 0)
        for D, last, c in ((bx, ny-1, 1), (by, nx-1, 0)):
            for key, E in D.items():
                if key[2] in (l.floors or range(1, nz+1)) and (l.where == 'all' or (key[c] in (0, last)) == (l.where == 'outer')):
                    for e in E: b.line_load(p, e, l.case, -l.line, group=l.case); T[l.case] += l.line*b.length(p, e)
    p.info['building'] = {'plan_m': [X[-1], Y[-1]], 'height_m': Z[-1], 'floor_levels_m': Z[1:], 'floor_masters': masters, 'area_all_floors_m2': r6(X[-1]*Y[-1]*nz)}; p.info['loads_total_kN'] = {k: round(v, 3) for k, v in T.items()}
    if q.storey_table:
        for k, z in enumerate(Z): p.add('STOR', {'STORY_NAME': 'Base' if not k else '%dF' % k, 'STORY_LEVEL': z, 'bFLOOR_DIAPHRAGM': False, 'WIND_FLOOR_WIDTH_X': X[-1], 'WIND_FLOOR_WIDTH_Y': Y[-1], 'WIND_CENTER_X': mid[0], 'WIND_CENTER_Y': mid[1], 'WIND_ECCENT_X': 0, 'WIND_ECCENT_Y': 0, 'SEIS_ACC_ECCENT_X': 0, 'SEIS_ACC_ECCENT_Y': 0, 'SEIS_INHERENT_ECCENT_X': 0, 'SEIS_INHERENT_ECCENT_Y': 0, 'SEIS_TORSIONAL_AMP_FACTOR_X': 1, 'SEIS_TORSIONAL_AMP_FACTOR_Y': 1})
        p.warn.append('The storey table is not in the key list of Civil NX 2026 that this server knows. If MIDAS refuses it, use storey_table=false: nothing else depends on it.')
    if not q.slab: p.warn.append('No slab: its weight and the floor loads are missing.')
    if not q.rigid_floors and not plates: p.warn.append('Floors are neither plates nor rigid in plan: every frame carries its horizontal load alone.')
    if q.walls: p.notes.append('Beams above a wall and columns beside it lie on the same nodes as the wall plates; both stiffnesses act together.')
    p.notes += ['Beams, columns and slab lie on the centre lines. Beam weight and slab weight overlap where the beam depth contains the slab.', 'Uncracked stiffness. For cracked sections use midas_change_properties (stiffness, plate_stiffness).', 'Next: midas_building_seismic, midas_building_wind, analysis, midas_storey_drift.']

# ------------------------------------------------------------------ portal frame sheds
class ShedWind(Strict): case: Case; left_wall: Annotated[float, Field(description='Net kN/m2 on each face, + towards the face, - suction')]; left_roof: float; right_roof: float; right_wall: float
class Shed(Strict):
    name: Name; span: Pos; eaves: Annotated[float, Field(gt=0, description='Column height, m')]; ridge: Annotated[float, Field(gt=0, description='Ridge above the eaves, m')]; bays: Annotated[list[Pos], Field(min_length=1, max_length=60, description='Distance between the frames, m')]; columns: Member; rafters: Member; ties: Annotated[Member, Field(description='Along the shed at eaves and ridge')]
    purlins: Optional[Member] = None; purlins_per_slope: Annotated[int, Field(ge=1, le=30, description='Spaces between purlins on one slope')] = 6; bracing: Annotated[Optional[Member], Field(description='X bracing of walls and roof, pinned')] = None; braced_bays: Annotated[list[int], Field(description='1 = first bay')] = []; base: Literal['fixed', 'pinned']
    roof_dead: Annotated[float, Field(ge=0, description='Sheets and fixings, kN/m2 of slope')]; roof_live: Annotated[float, Field(ge=0, description='kN/m2 of plan')]; wind: Annotated[list[ShedWind], Field(max_length=8)] = []
    @model_validator(mode='after')
    def ok(self):
        if bool(self.bracing) != bool(self.braced_bays) or any(not 1 <= i <= len(self.bays) for i in self.braced_bays): raise ValueError('bracing and braced_bays belong together, bays are counted from 1')
        return self
def shed(p, q):
    p.unit(); g = Grid(p); nm = q.name+' '; X = [0.0]+[r6(v) for v in np.cumsum(q.bays)]; n = q.purlins_per_slope; H, R, s = q.eaves, q.eaves+q.ridge, q.span/2; slope = math.hypot(s, q.ridge); side = {}
    roof = lambda x, i: (x, s*i/n, H+q.ridge*i/n) if i <= n else (x, q.span-s*(2*n-i)/n, H+q.ridge*(2*n-i)/n)
    for f, x in enumerate(X):
        side[f, 'left_wall'] = g.bar((x, 0, 0), (x, 0, H), q.columns, nm+'Columns')[0]; side[f, 'right_wall'] = g.bar((x, q.span, 0), (x, q.span, H), q.columns, nm+'Columns')[0]
        side[f, 'left_roof'] = g.bar((x, 0, H), (x, s, R), q.rafters, nm+'Rafters', n)[0]; side[f, 'right_roof'] = g.bar((x, s, R), (x, q.span, H), q.rafters, nm+'Rafters', n)[0]
    for a, c in zip(X, X[1:]):
        for i in range(2*n+1):
            if i in (0, n, 2*n): g.bar(roof(a, i), roof(c, i), q.ties, nm+'Ties')
            elif q.purlins: g.bar(roof(a, i), roof(c, i), q.purlins, nm+'Purlins')
    for i in q.braced_bays:
        a, c = X[i-1], X[i]
        for P, Q in (((0, 0), (0, H)), ((q.span, 0), (q.span, H)), ((0, H), (s, R)), ((q.span, H), (s, R))): g.bar((a, *P), (c, *Q), q.bracing, nm+'Bracing', truss=True); g.bar((c, *P), (a, *Q), q.bracing, nm+'Bracing', truss=True)
    [b.support(p, k, FIX[q.base], nm+'Base') for P, k in g.X.items() if P[2] == 0]; g.done(); selfweight(p, nm+'Self weight'); T = {}
    trib = lambda f: ((X[f]-X[f-1] if f else 0)+(X[f+1]-X[f] if f+1 < len(X) else 0))/2
    for case, typ, w in ((nm+'Roof dead', 'DC', q.roof_dead), (nm+'Roof live', 'LR', q.roof_live*2*s/2/slope)):
        if not w: continue
        p.case(case, typ); p.group('LDGR', case); T[case] = w*2*slope*X[-1]
        for (f, k), E in side.items():
            if 'roof' in k: [b.line_load(p, e, case, -w*trib(f), group=case) for e in E]
    c0, s0 = s/slope, q.ridge/slope; way = {'left_wall': (1, 0), 'right_wall': (-1, 0), 'left_roof': (s0, -c0), 'right_roof': (-s0, -c0)}
    for v in q.wind:
        p.case(v.case, 'W'); p.group('LDGR', v.case); T[v.case] = {'Y': 0, 'Z': 0}
        for (f, k), E in side.items():
            w = getattr(v, k)*trib(f)
            for e in E:
                for d, u in zip(('GY', 'GZ'), way[k]):
                    if abs(w*u) > 1e-9: b.line_load(p, e, v.case, w*u, d, group=v.case); T[v.case][d[1]] += w*u*b.length(p, e)
    p.info['loads_total_kN'] = {k: round(v, 3) if not isinstance(v, dict) else {a: round(x, 3) for a, x in v.items()} for k, v in T.items()}; p.info['shed'] = {'length_m': X[-1], 'roof_angle_degrees': round(math.degrees(math.atan2(q.ridge, s)), 2), 'slope_length_m': round(slope, 4), 'span_direction': 'Y'}
    if not q.bracing: p.warn.append('No bracing: along the shed only the frame action of the ties holds the building.')
    p.notes += ['Roof loads and wind stand directly on the frames, by the width that belongs to each frame. Purlins get no local bending here.', 'Wind pressures must hold outside and inside pressure together (IS 875 Part 3); they come from the user.']

# ------------------------------------------------------------------ box culverts
class Culvert(Strict):
    name: Name; cells: Annotated[int, Field(ge=1, le=8)]; clear_width: Pos; clear_height: Pos; top: Annotated[float, Field(gt=0, description='Thickness, m')]; bottom: Pos; outer_wall: Pos; inner_wall: Optional[Pos] = None; material: Mat; divisions: Annotated[int, Field(ge=4, le=40, description='Pieces per slab span and wall')] = 10
    subgrade_modulus: Annotated[float, Field(gt=0, description='kN/m3, from the soil report')]; sideways: Annotated[float, Field(gt=0, le=1, description='Horizontal soil spring as share of the vertical one')] = .5
    fill: Annotated[float, Field(ge=0, description='Earth above the top slab, m')]; soil_weight: Annotated[float, Field(gt=0, le=25, description='kN/m3')]; earth_coefficient: Annotated[float, Field(gt=0, le=1, description='At rest for a stiff box, 0.5 is usual')]
    wearing_coat: Annotated[float, Field(ge=0, description='kN/m2')] = 0; live_top: Annotated[float, Field(ge=0, description='Live load after spreading through fill and slab, kN/m2, with impact; from the user')] = 0; live_surcharge: Annotated[float, Field(ge=0, description='Height of earth that stands for traffic beside the box, m (IRC:6 cl. 214: 1.2 m)')] = 0; water_depth: Annotated[float, Field(ge=0, description='Inside the cells, m')] = 0
    @model_validator(mode='after')
    def ok(self):
        if self.cells > 1 and not self.inner_wall: raise ValueError('more than one cell needs inner_wall')
        if self.water_depth > self.clear_height: raise ValueError('the water is deeper than the cell')
        return self
def culvert(p, q):
    p.unit(); g = Grid(p); nm = q.name+' '; t = q.inner_wall or 0; H = q.clear_height+q.top/2+q.bottom/2; n = q.divisions; X = [0.0]
    for i in range(q.cells): X.append(r6(X[-1]+q.clear_width+(q.outer_wall if i == 0 else t)/2+(q.outer_wall if i == q.cells-1 else t)/2))
    M = lambda k, h: Member(section=b.Rect(shape='rectangle', name=nm+k, depth=h, width=1), material=q.material); mt, mb, mo, mi = M('top', q.top), M('bottom', q.bottom), M('outer wall', q.outer_wall), M('inner wall', t) if q.cells > 1 else None; top, bot, wall = [], [], []
    for a, c in zip(X, X[1:]): bot += g.bar((a, 0, 0), (c, 0, 0), mb, nm+'Bottom slab', n)[0]; top += g.bar((a, 0, H), (c, 0, H), mt, nm+'Top slab', n)[0]
    for i, x in enumerate(X): wall.append(g.bar((x, 0, 0), (x, 0, H), mo if i in (0, q.cells) else mi, nm+'Walls', n)[0])
    S = {}
    for e in bot:
        for k in p.new['ELEM'][str(e)]['NODE']: S[k] = S.get(k, 0)+b.length(p, e)/2
    ground(p, S, q.subgrade_modulus, q.sideways, nm+'Soil', True); [b.support(p, k, '0101010', nm+'Plane') for k in g.X.values()]; g.done(); selfweight(p, nm+'Self weight'); L = X[-1]; T = {}
    def down(case, typ, w):
        if w: p.case(case, typ); p.group('LDGR', case); [b.line_load(p, e, case, -w, group=case) for e in top]; T[case] = {'down': round(w*L, 3)}
    down(nm+'Fill', 'EV', q.fill*q.soil_weight); down(nm+'Wearing coat', 'DW', q.wearing_coat); down(nm+'Live top', 'L', q.live_top); K, w = q.earth_coefficient, q.soil_weight; z0 = q.fill+q.top/2
    def sidep(case, typ, f, walls):
        p.case(case, typ); p.group('LDGR', case); o = {}
        for i, s in walls:
            share(p, wall[i], case, lambda z: s*f(z), [H/2], case, direction='GX'); o['left' if i == 0 else 'right' if i == q.cells else 'wall %d' % i] = round((f(0)+f(H))/2*H, 3)
        T[case] = {'on each wall': o}
    ep = lambda z: K*w*(z0+H-z)
    sidep(nm+'Earth left', 'EH', ep, [(0, 1)]); sidep(nm+'Earth right', 'EH', ep, [(q.cells, -1)])
    if q.live_surcharge: sidep(nm+'Surcharge L', 'LS', lambda z: K*w*q.live_surcharge, [(0, 1)]); sidep(nm+'Surcharge R', 'LS', lambda z: K*w*q.live_surcharge, [(q.cells, -1)])
    if q.water_depth:
        c = nm+'Water inside'; h = q.water_depth; zb = q.bottom/2; p.case(c, 'WA'); p.group('LDGR', c); f = lambda z: 9.81*min(h, max(0, zb+h-z))
        for i, s in ((0, -1), (q.cells, 1)): share(p, wall[i], c, lambda z: s*f(z), [zb, zb+h], c, direction='GX')
        [b.line_load(p, e, c, -9.81*h, group=c) for e in bot]; T[c] = {'down': round(9.81*h*L, 3)}; p.notes.append('Water stands in all cells, so the inner walls feel nothing from it. One empty cell needs an own load case.')
    p.info['loads'] = T; p.info['frame'] = {'spans_c_c_m': [r6(c-a) for a, c in zip(X, X[1:])], 'height_c_c_m': r6(H), 'strip_m': 1.0}
    p.notes += ['Strip of 1 m along the culvert, plane frame. Results are per metre.', 'Haunches and the stiff corners are not in the model. Design moments may be taken at the face of the walls.', 'The soil springs also pull. If a spring force turns to tension, the bottom slab lifts there: check the reactions of every combination.', 'Earth from left and right are separate cases, so that unbalanced earth can be combined.']
    if q.fill < .6 and q.live_top: p.warn.append('Little fill: wheel loads stand almost as points on the slab. One even pressure may not be enough; put wheels at the worst places.')

# ------------------------------------------------------------------ tanks
class Tank(Strict):
    name: Name; shape: Literal['rectangular', 'circular']; length: Annotated[Optional[float], Field(gt=0, description='Rectangular: along X, centre to centre of the walls, m')] = None; width: Optional[Pos] = None; diameter: Annotated[Optional[float], Field(gt=0, description='Circular: to the centre of the wall, m')] = None; height: Annotated[float, Field(gt=0, description='From the middle of the base slab to the top of the wall, m')]
    wall: Pos; base: Pos; roof: Optional[Pos] = None; material: Mat; mesh: Annotated[float, Field(gt=.05, le=3, description='Plate size, m')]; liquid_depth: Annotated[float, Field(gt=0, description='From the middle of the base slab, m')]; liquid_weight: Annotated[float, Field(gt=0, le=30, description='kN/m3; water 9.81')] = 9.81
    foundation: Annotated[Literal['soil', 'fixed_base', 'wall_line'], Field(description='soil: springs under the base slab. fixed_base: all base nodes held. wall_line: held only under the walls (tank on a ring beam or on walls)')]; subgrade_modulus: Annotated[Optional[float], Field(gt=0, description='kN/m3, from the soil report')] = None; sideways: Annotated[float, Field(gt=0, le=1)] = .5
    earth_depth: Annotated[float, Field(ge=0, description='Earth outside above the base, m')] = 0; soil_weight: Optional[Pos] = None; earth_coefficient: Annotated[Optional[float], Field(gt=0, le=1)] = None; roof_live: Annotated[float, Field(ge=0, description='kN/m2')] = 0
    @model_validator(mode='after')
    def ok(self):
        if (self.shape == 'circular') != (self.diameter is not None) or (self.shape == 'rectangular') != (self.length is not None and self.width is not None): raise ValueError('rectangular needs length and width, circular needs diameter')
        if (self.foundation == 'soil') != (self.subgrade_modulus is not None): raise ValueError('subgrade_modulus is for foundation soil, and needed there')
        if self.liquid_depth > self.height or self.earth_depth > self.height: raise ValueError('liquid or earth is higher than the wall')
        if self.earth_depth and (self.soil_weight is None or self.earth_coefficient is None): raise ValueError('earth_depth needs soil_weight and earth_coefficient')
        if self.roof_live and not self.roof: raise ValueError('roof_live needs roof')
        return self
def tank(p, q):
    p.unit(); g = Grid(p); nm = q.name+' '; m = b.mat(p, q.material); tw, tb = b.thick(p, q.wall), b.thick(p, q.base); tr = b.thick(p, q.roof) if q.roof else None; nz = max(2, math.ceil(q.height/q.mesh)); floor = {}
    def slab(z, t, group):
        E = []
        if q.shape == 'rectangular':
            a, c = max(2, math.ceil(q.length/q.mesh)), max(2, math.ceil(q.width/q.mesh)); f = lambda i, j: g.at((q.length*i/a, q.width*j/c, z))
            for i in range(a):
                for j in range(c): E.append(g.plate([f(i, j), f(i+1, j), f(i+1, j+1), f(i, j+1)], m, t, group))
        else:
            R = q.diameter/2; k = 4*max(3, math.ceil(math.pi*R/2/q.mesh)); nr = max(2, math.ceil(R/q.mesh)); f = lambda i, j: g.at((R*i/nr*math.cos(2*math.pi*(j % k)/k), R*i/nr*math.sin(2*math.pi*(j % k)/k), z))
            for j in range(k):
                E.append(g.plate([g.at((0, 0, z)), f(1, j), f(1, j+1)], m, t, group))
                for i in range(1, nr): E.append(g.plate([f(i, j), f(i+1, j), f(i+1, j+1), f(i, j+1)], m, t, group))
        return E
    bot = slab(0, tb, nm+'Base')
    if q.shape == 'rectangular':
        a, c = max(2, math.ceil(q.length/q.mesh)), max(2, math.ceil(q.width/q.mesh)); L, W = q.length, q.width; ring = [(L*i/a, 0) for i in range(a)]+[(L, W*j/c) for j in range(c)]+[(L-L*i/a, W) for i in range(a)]+[(0, W-W*j/c) for j in range(c)]; area = L*W
    else: R = q.diameter/2; k = 4*max(3, math.ceil(math.pi*R/2/q.mesh)); ring = [(R*math.cos(2*math.pi*j/k), R*math.sin(2*math.pi*j/k)) for j in range(k)]; area = k/2*R*R*math.sin(2*math.pi/k)
    Z = [q.height*i/nz for i in range(nz+1)]; walls = []
    for u, v in zip(ring, ring[1:]+ring[:1]):                                 # counter-clockwise: the normal of every wall plate looks outward
        for z, y in zip(Z, Z[1:]): walls.append((g.plate([g.at((*u, z)), g.at((*v, z)), g.at((*v, y)), g.at((*u, y))], m, tw, nm+'Walls'), z, y))
    top = slab(q.height, tr, nm+'Roof') if q.roof else []
    S = corners(p, bot)
    if q.foundation == 'soil': ground(p, S, q.subgrade_modulus, q.sideways, nm+'Soil')
    else: [b.support(p, n, FIX['fixed'] if q.foundation == 'fixed_base' else FIX['pinned'], nm+'Support') for P, n in g.X.items() if P[2] == 0 and (q.foundation == 'fixed_base' or any(math.hypot(P[0]-x, P[1]-y) < 1e-3 for x, y in ring))]
    g.done(); selfweight(p, nm+'Self weight'); T = {}
    def on_walls(case, typ, w, depth, sign):
        p.case(case, typ); p.group('LDGR', case); f = lambda z: w*max(0, depth-z)
        for e, z, y in walls:
            if z < depth-1e-9:
                if y > depth+1e-6 and depth > 0: cut.add(case)
                press(p, e, case, sign*plate_axis(p, e)[2], [f(z), f(z), f(y), f(y)], case)
    cut = set(); c = nm+'Liquid'; on_walls(c, 'WA', q.liquid_weight, q.liquid_depth, 1); [press(p, e, c, (0, 0, 1), -q.liquid_weight*q.liquid_depth, c) for e in bot]; T[c] = {'down_kN': round(q.liquid_weight*q.liquid_depth*area, 3), 'pressure_at_base_kN_m2': round(q.liquid_weight*q.liquid_depth, 3)}
    if q.shape == 'circular': T[c]['hoop_force_by_hand_at_base_kN_per_m'] = round(q.liquid_weight*q.liquid_depth*q.diameter/2, 2)
    if q.earth_depth: on_walls(nm+'Earth', 'EH', q.soil_weight*q.earth_coefficient, q.earth_depth, -1); T[nm+'Earth'] = {'pressure_at_base_kN_m2': round(q.soil_weight*q.earth_coefficient*q.earth_depth, 3)}
    if q.roof_live: c = nm+'Roof live'; p.case(c, 'L'); p.group('LDGR', c); [press(p, e, c, (0, 0, 1), -q.roof_live, c) for e in top]; T[c] = {'down_kN': round(q.roof_live*area, 3)}
    if cut: p.warn.append('The surface of %s lies inside a row of plates: the pressure there is a little too high. Choose the mesh so that a row ends at that level for an exact load.' % ', '.join(x.strip() for x in sorted(cut)))
    p.info['loads'] = T; p.info['plates'] = {'base': len(bot), 'walls': len(walls), 'roof': len(top)}
    if q.foundation == 'soil': p.notes.append('The soil springs also pull: check that no reaction turns to tension.')
    p.notes += ['Full and empty tank, with and without earth outside, must be combined by the user.', 'The hoop force by hand is for a wall that can move freely at its foot; a wall fixed to the base has less hoop force and more vertical bending there.', 'Earthquake with moving water (IS 1893 Part 2), crack width (IS 3370) and temperature are not included.']

# ------------------------------------------------------------------ cable-stayed bridges
class CableStayed(Strict):
    name: Name; side_spans: Annotated[list[Pos], Field(min_length=1, max_length=2, description='Two side spans: two pylons. One side span: one pylon')]; main_span: Pos; width: Annotated[float, Field(gt=0, description='Between the two edge girders, m')]; cables_per_side: Annotated[int, Field(ge=2, le=40, description='On each side of a pylon, per cable plane')]
    pylon_above_deck: Pos; pylon_below_deck: Pos; anchor_zone: Annotated[float, Field(ge=0, le=1, description='Part of the pylon height with cable anchors: 0 = fan, 1 = harp, about 0.4 = semi-fan')]; leg_offset: Annotated[float, Field(gt=0, le=5, description='From the edge girder out to the pylon leg, m')] = 1.0
    edge_girder: Member; cross_beam: Member; pylon: Annotated[Member, Field(description='Angle 0: the depth of the leg lies along the bridge')]; pylon_beam: Member; cable: Annotated[Member, Field(description='One cable; section = steel area')]; deck_dead_load: Annotated[float, Field(ge=0, description='Slab, coat and barriers for the whole width, kN/m. Spread evenly across and put on the cross beams. 0 when these loads come from the load tools')]
    first_tension: Annotated[bool, Field(description='Pretension case with a first guess: each cable carries its own piece of deck')]
def cable_stayed(p, q):
    p.unit(); g = Grid(p); nm = q.name+' '; n = q.cables_per_side; two = len(q.side_spans) == 2; a = q.side_spans[0]; T1, T2 = a, a+q.main_span; end = T2+q.side_spans[1] if two else T2; w = q.width/2; H, z0 = q.pylon_above_deck, q.anchor_zone; P = [T1, T2] if two else [T1]; at = {}
    def side(x, L, d, mid): s = L/(2*n+1) if mid else L/n; return [(r6(x+d*s*i), i) for i in range(1, n+1)]
    for k, x in enumerate(P):
        at[x] = side(x, (q.side_spans[0] if k == 0 else q.main_span), -1, k == 1)+side(x, q.main_span if k == 0 else q.side_spans[1], 1, two and k == 0)
    X = sorted({0.0, r6(end)} | {r6(x) for x in P} | {x for L in at.values() for x, _ in L}); G = {}; cab = []
    for y, k in ((w, 'L'), (-w, 'R')):
        for u, v in zip(X, X[1:]): E, N = g.bar((u, y, 0), (v, y, 0), q.edge_girder, nm+'Edge girders'); g.put(nm+'Edge girder '+k, N, E)          # each line also alone, for the load tools
    XB = [g.bar((x, w, 0), (x, -w, 0), q.cross_beam, nm+'Cross beams')[0][0] for x in X]; trib = [((X[j]-X[j-1] if j else 0)+(X[j+1]-X[j] if j+1 < len(X) else 0))/2 for j in range(len(X))]          # deck length that each cross beam carries
    for k, x in enumerate(P):
        legs = []
        for s in (1, -1):
            y = s*(w+q.leg_offset); L = sorted({0.0, r6(H)} | {r6(H*(1-z0*(1-i/n))) for i in range(1, n+1)}); g.bar((x, y, -q.pylon_below_deck), (x, y, 0), q.pylon, nm+'Pylons')
            for u, v in zip(L, L[1:]): g.bar((x, y, u), (x, y, v), q.pylon, nm+'Pylons')
            b.support(p, g.at((x, y, -q.pylon_below_deck)), FIX['fixed'], nm+'Pylon feet'); legs.append(y)
            for xa, i in at[x]:
                e = g.bar((xa, s*w, 0), (x, y, H*(1-z0*(1-i/n))), q.cable, nm+'Cables', truss=True)[0][0]; cab.append((e, xa, x))
            i = p.next('ELNK'); p.group('BNGR', nm+'Deck on pylon'); up, dn = g.at((x, s*w, 0)), g.at((x, y, 0))                        # local x from the leg inwards: y = up or across; stiff along the link, vertical, and along the bridge at the first pylon
            p.add('ELNK', {'NODE': [dn, up], 'LINK': 'GEN', 'ANGLE': 0, 'R_S': [False]*6, 'SDR': [1e6, 1e6 if k == 0 else 0, 1e6, 0, 0, 0], 'bSHEAR': False, 'DR': [.5, .5], 'BNGR_NAME': nm+'Deck on pylon'}, i)
        g.bar((x, legs[0], H), (x, legs[1], H), q.pylon_beam, nm+'Pylon beams')
    for x in (0.0, r6(end)): [b.support(p, g.at((x, y, 0)), '0110000' if y > 0 else '0010000', nm+'Abutments') for y in (w, -w)]
    g.done(); selfweight(p, nm+'Self weight'); D = q.deck_dead_load/2
    if D: c = nm+'Deck dead'; p.case(c, 'DC'); p.group('LDGR', c); [b.line_load(p, e, c, -q.deck_dead_load/q.width*t, group=c, at=0) for e, t in zip(XB, trib)]; p.info['loads_total_kN'] = {c: r6(2*D*end)}; t = max(trib); p.info['cross_beam_by_hand'] = {'deck_length_m': r6(t), 'load_kN_per_m': r6(q.deck_dead_load/q.width*t), 'moment_simply_supported_kNm': r6(q.deck_dead_load*t*q.width/8)}; p.notes.append('Deck dead load: spread evenly between the edge girders and put on the cross beams, each with the deck up to the middle of the next panels. For barriers at their true place use midas_superimposed_load and leave them out of deck_dead_load.')
    if q.first_tension:
        import checks
        t, k, _ = g.of(q.edge_girder); A = checks.areas(checks.Model(p.m, {'NODE': {}, 'ELEM': {}, 'SECT': p.now('SECT')})); A1 = A.get(str(k)); den = b.weight_of(p, t); w1 = D+(A1*den if A1 else 0); c = nm+'Cable tension'; p.case(c, 'PS'); p.group('LDGR', c); O = []; miss = not A1
        for e, xa, x in cab:
            j = X.index(xa); N = p.new['NODE']; u, v = [np.array([N[str(z)][q0] for q0 in 'XYZ']) for z in p.new['ELEM'][str(e)]['NODE']]; F = w1*trib[j]*np.linalg.norm(v-u)/abs(v[2]-u[2]); p.item('PTNS', e, {'LCNAME': c, 'GROUP_NAME': c, 'TENSION': round(F, 2)}); O.append(F)
        p.info['first_tension_kN'] = {'smallest': round(min(O), 1), 'largest': round(max(O), 1)}; p.notes.append('First tension = weight of the deck piece of each cable (deck dead load%s) divided by the sine of its slope. It is only a start: find the final tensions in MIDAS with Unknown Load Factor or by construction stages.' % ('' if miss else ' and edge girder; cross beams not counted'))
    p.info['for_the_load_tools'] = {'girder_groups': [nm+'Edge girder L', nm+'Edge girder R'], 'cross_beam_group': nm+'Cross beams'}; p.info['cable_stayed'] = {'pylons_at_m': P, 'cables': len(cab), 'flattest_cable_degrees': round(min(math.degrees(math.atan2(H*(1-z0*(1-i/n)), abs(xa-x))) for x, L in at.items() for xa, i in L), 1), 'pylon_to_main_span': '1/%.1f' % (q.main_span/H)}
    if p.info['cable_stayed']['flattest_cable_degrees'] < 21: p.warn.append('The flattest cable stands at less than about 21 degrees: it works poorly and sags much.')
    p.notes += ['Cables are truss members: they also take compression and do not sag here. For the real behaviour change them to cable elements and run a geometric nonlinear analysis.', 'The deck is held along the bridge only at the first pylon.', 'Deck slab stiffness, stay sag, wind stability and construction stages are not in this model.']

# ------------------------------------------------------------------ free frames
class Path(Strict):
    points: Annotated[list[str], Field(min_length=2, max_length=500, description='Names of points, one after the other')]; section: b.Section | str; material: Mat; group: Annotated[str, Field(min_length=1, max_length=20)]; pieces: Annotated[int, Field(ge=1, le=200, description='Between two points')] = 1; angle: Annotated[float, Field(ge=-360, le=360)] = 0
    kind: Annotated[Literal['beam', 'truss', 'tension_only', 'compression_only'], Field(description='The last two need a nonlinear analysis')] = 'beam'
class Face(Strict): corners: Annotated[list[str], Field(min_length=3, max_length=4)]; thickness: Pos; material: Mat; group: Annotated[str, Field(min_length=1, max_length=20)]; mesh: Annotated[tuple[int, int], Field(description='Plates along the first and second side (four corners)')] = (1, 1)
class Free(Strict):
    points: Annotated[dict[str, Annotated[list[float], Field(min_length=3, max_length=3)]], Field(min_length=2, max_length=5000, description='{"A": [X, Y, Z]} in m')]; members: Annotated[list[Path], Field(max_length=1000)] = []; plates: Annotated[list[Face], Field(max_length=500)] = []
    supports: Annotated[dict[str, str], Field(description='{"A": "fixed" | "pinned" | "1110000"}: X, Y, Z, rotations X, Y, Z, warping; 1 = held')] = {}; self_weight_case: Annotated[Optional[str], Field(max_length=20)] = None
def dof(s):
    s = FIX.get(s, s); s = s+'0' if len(s) == 6 else s
    if len(s) != 7 or set(s)-{'0', '1'}: raise MidasError('Support "%s": use fixed, pinned or six or seven digits of 0 and 1.' % s)
    return s
def free(p, q):
    p.unit(); g = Grid(p); old = {tuple(round(float(r[c]), 4)+0.0 for c in 'XYZ'): int(k) for k, r in p.have('NODE').items()}; g.X.update(old); P = lambda n: q.points[n] if n in q.points else fail(n)
    def fail(n): raise MidasError('Point "%s" is not in points.' % n)
    if not q.members and not q.plates: raise MidasError('Give members or plates.')
    for m in q.members:
        x = Member(section=m.section, material=m.material, angle=m.angle)
        for u, v in zip(m.points, m.points[1:]):
            if np.linalg.norm(np.subtract(P(u), P(v))) < 1e-4: raise MidasError('Points %s and %s lie at the same place.' % (u, v))
            for e in g.bar(P(u), P(v), x, m.group, m.pieces, m.kind == 'truss')[0]:
                if m.kind.endswith('only'): p.new['ELEM'][str(e)].update(TYPE='TENSTR' if m.kind[0] == 't' else 'COMPTR', STYPE=1)
    for f in q.plates:
        m, t = b.mat(p, f.material), b.thick(p, f.thickness); C = [np.array(P(n), float) for n in f.corners]; a, c = f.mesh
        if len(C) == 3:
            if f.mesh != (1, 1): raise MidasError('A three-cornered plate cannot be divided here.')
            g.plate([g.at(x) for x in C], m, t, f.group); continue
        if min(a, c) < 1 or a*c > 40000: raise MidasError('mesh must be two numbers from 1.')
        N = lambda i, j: g.at(C[0]*(1-i/a)*(1-j/c)+C[1]*i/a*(1-j/c)+C[2]*i/a*j/c+C[3]*(1-i/a)*j/c); [g.plate([N(i, j), N(i+1, j), N(i+1, j+1), N(i, j+1)], m, t, f.group) for i in range(a) for j in range(c)]
    for n, s in q.supports.items():
        k = tuple(round(float(c), 4)+0.0 for c in P(n))
        if k not in g.X: raise MidasError('Support point %s has no member.' % n)
        b.support(p, g.X[k], dof(s))
    g.done(); p.info['nodes'] = {n: g.X[k] for n, v in q.points.items() for k in [tuple(round(float(c), 4)+0.0 for c in v)] if k in g.X} if len(q.points) <= 200 else 'more than 200 points'; miss = [n for n, v in q.points.items() if tuple(round(float(c), 4)+0.0 for c in v) not in g.X]
    if miss: p.warn.append('Points without a member: '+', '.join(miss[:20]))
    if any(m.kind.endswith('only') for m in q.members): p.warn.append('Tension-only or compression-only members: MIDAS solves them by iteration; results of single cases must not be added. Use midas_nonlinear and one load case for loads that act together.')
    if q.self_weight_case: selfweight(p, q.self_weight_case)
    if not q.supports and not p.now('CONS'): p.warn.append('No support given.')
