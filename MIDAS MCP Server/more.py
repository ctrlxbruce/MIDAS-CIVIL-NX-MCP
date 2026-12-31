"""Further data for any model: force-deformation functions, stage age and creep, camber, pipe cooling, masses, notional size, axes of nodes, temperatures of single parts, support excitation, solids between faces, mesh files, crossing members, plates between lines, soft selection, cutting lines.
Formats follow the official manual and the MIT library midas_civil of MIDASIT; the code here is new. Units kN, m."""
import math, os
from typing import Annotated, Literal, Optional, Union
import numpy as np
from pydantic import Field, model_validator
import analysis, anymodel as A, bridge as b, checks
from core import Strict
from midas_client import MidasError
Pos, Zero, r6, Nums, Vec, xyz, nodes = b.Pos, b.Zero, b.r6, A.Nums, A.Vec, A.xyz, A.nodes; Name = Annotated[str, Field(min_length=1, max_length=20)]
some = lambda L: checks.some(sorted(L))
def once(what, L):
    """A node or element may stand in one line of the input only"""
    d = {x for x in L if L.count(x) > 1} if len(L) < 3000 else {x for x, n in __import__('collections').Counter(L).items() if n > 1}
    if d: raise MidasError('%s %s given more than once.' % (what, some(d)))

# ------------------------------------------------------------------ functions, stages, camber
def force_function(p, name, kind, symmetric, points):
    p.unit(); X = [x for x, _ in points]
    if any(y <= x for x, y in zip(X, X[1:])): raise MidasError('The displacements must rise from point to point.')
    if symmetric and (X[0] != 0 or points[0][1] != 0): raise MidasError('A symmetric function starts at [0, 0] and is given for the positive side only.')
    if not symmetric and not X[0] <= 0 <= X[-1]: raise MidasError('An unsymmetric function must reach over displacement 0.')
    if any(x*y < 0 for x, y in points): raise MidasError('Force and displacement must have the same sign: the link would push the parts apart.')
    k = b.same(p, 'MLFC', 'NAME', name, {'NAME': name, 'TYPE': 'FORCE' if kind == 'force' else 'MOMENT', 'SYMM': symmetric, 'FUNC_ID': 0, 'ITEMS': [{'X': float(x), 'Y': float(y)} for x, y in points]})
    S = [(d[1]-c[1])/(d[0]-c[0]) for c, d in zip(points, points[1:])]; p.info.update(function=k, first_stiffness=r6(S[0]), last_stiffness=r6(S[-1]))
    if S[-1] < 0: p.warn.append('The curve falls at its end: the solver may not converge.')
    p.notes.append('Use it with midas_boundary: link of kind force_deformation with function = "%s". It acts only in a nonlinear or time history analysis.' % name)
class Age(Strict): elements: Nums; days: Annotated[float, Field(gt=0, le=40000)]; load_group: Name
class Creep(Strict): elements: Nums; creep: Annotated[float, Field(ge=0, le=10)]; load_group: Name
def stage_time(p, ages, creep):
    p.unit(); n = 0
    if not ages and not creep: raise MidasError('Give ages or creep.')
    on = {str(x.get('LOAD_NAME')) for r in p.have('STAG').values() for x in r.get('ACT_LOAD') or [] if isinstance(x, dict)}
    for t, L, f, v in (('TMLD', ages, 'DAY', 'days'), ('CRPC', creep, 'CREEP', 'creep')):
        for q in L:
            p.group('LDGR', q.load_group)
            for e in A.numbers(p, q.elements):
                if any(x.get('GROUP_NAME') == q.load_group for x in (p.now(t).get(str(e)) or {}).get('ITEMS') or []): raise MidasError('Element %d has a value in load group %s already.' % (e, q.load_group))
                p.item(t, e, {'GROUP_NAME': q.load_group, f: getattr(q, v)}); n += 1
            if q.load_group not in on: p.warn.append('Load group "%s" is switched on in no construction stage yet: until then these values do nothing.' % q.load_group)
    p.info['values'] = n; p.notes.append('The value works from the stage in which its load group is switched on. ages: the elements become so many days older in that stage. creep: this coefficient replaces the one of the material function.')
class NodeCamber(Strict): node: int; camber: Annotated[float, Field(description='User camber, m, up positive')]; deformation: Annotated[float, Field(description='m')] = 0
class Arch(Strict): nodes: Annotated[Nums, Field(description='One line of nodes, such as the girder line')]; middle: Annotated[float, Field(description='Camber in the middle, m')]
def camber(p, values, parabola):
    p.unit()
    if (not values) == (parabola is None): raise MidasError('Give either values or parabola.')
    if parabola:
        N = A.numbers(p, parabola.nodes, 'NODE'); P = np.array([xyz(p, n) for n in N]); d = np.linalg.norm(P[:, None, :2]-P[None, :, :2], axis=2); i, j = np.unravel_index(d.argmax(), d.shape); L = d[i, j]
        if L < 1e-6: raise MidasError('The nodes lie on one vertical line.')
        s = (P[:, :2]-P[i, :2])@(P[j, :2]-P[i, :2])/L; V = [(n, r6(4*parabola.middle*x*(L-x)/L**2), 0) for n, x in zip(N, s)]; p.info['span_m'] = r6(L)
    else: V = [(q.node, q.camber, q.deformation) for q in values]
    once('Nodes', [n for n, _, _ in V])
    for n, c, d in V: p.change('CMCS', n, {'DEFORM': d, 'USER': c}) if str(n) in p.have('CMCS') else p.add('CMCS', {'DEFORM': d, 'USER': c}, n)
    p.info.update(nodes=len(V), largest_camber_m=max(abs(c) for _, c, _ in V)); p.notes.append('This table feeds the camber output of MIDAS only. It does not lift the geometry of the model.')

# ------------------------------------------------------------------ heat of hydration
class Cooling(Strict):
    name: Name; path: Annotated[Optional[list[Vec]], Field(min_length=2, max_length=200, description='Corner points of the pipe in m; it takes all nodes on these lines, so the mesh must have nodes there')] = None; nodes: Annotated[Optional[list[int]], Field(min_length=2, max_length=5000, description='Instead of path: the nodes one after the other')] = None
    diameter: Annotated[float, Field(gt=0, lt=.3, description='Inside, m')]; convection: Annotated[float, Field(gt=0, lt=5000, description='Pipe wall to water, W/(m2 C)')]; water_temperature: Annotated[float, Field(ge=0, le=60)]; flow: Annotated[float, Field(gt=0, lt=50, description='m3/h per pipe')]
    first_stage: str; start_hour: Annotated[int, Field(ge=0, description='Hours after the start of first_stage')] = 0; last_stage: str; end_hour: Annotated[int, Field(gt=0, description='Hours after the start of last_stage')]
def pipe_cooling(p, L):
    p.unit(); S = [r.get('NAME') for _, r in sorted(p.have('HSTG').items(), key=lambda x: int(x[0]))]; E = [nodes(r) for r in p.have('ELEM').values() if r.get('TYPE') == 'SOLID']
    if not S or not E: raise MidasError('Pipe cooling needs solid elements and heat of hydration stages. Make them first with midas_hydration_heat.')
    own = {}; [own.setdefault(n, []).append(e) for e in E for n in e]; X = {n: xyz(p, n) for n in own}; edge = {frozenset((e[i], e[j])) for e in E for h in [len(e)//2] for i, j in ([(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)] if len(e) == 4 else [(k+o, (k+1) % h+o) for k in range(h) for o in (0, h)]+[(k, k+h) for k in range(h)])}; K = list(X); XX = np.array([X[n] for n in K])
    for q in L:
        if (q.path is None) == (q.nodes is None): raise MidasError('%s: give either path or nodes.' % q.name)
        for s in (q.first_stage, q.last_stage):
            if s not in S: raise MidasError('%s: no heat of hydration stage "%s". There are: %s' % (q.name, s, ', '.join(S)))
        if (S.index(q.first_stage), q.start_hour) >= (S.index(q.last_stage), q.end_hour): raise MidasError('%s: the cooling ends before it starts.' % q.name)
        N = list(q.nodes or [])
        for a, c in zip(q.path or [], (q.path or [])[1:]):
            a, c = np.array(a, float), np.array(c, float); l = np.linalg.norm(c-a)
            if l < 1e-6: raise MidasError('%s: two equal points in path.' % q.name)
            t = (XX-a)@(c-a)/l; off = np.linalg.norm(XX-a-np.outer(t, (c-a)/l), axis=1); hit = sorted((t[i], K[i]) for i in range(len(K)) if off[i] < 1e-3 and -1e-3 < t[i] < l+1e-3)
            if len(hit) < 2 or hit[0][0] > 1e-3 or hit[-1][0] < l-1e-3: raise MidasError('%s: the mesh has no nodes at the ends of the line from %s to %s.' % (q.name, r_(a), r_(c)))
            N += [n for _, n in hit if not N or n != N[-1]]
        if set(N)-set(own): raise MidasError('%s: nodes %s belong to no solid element.' % (q.name, some(set(N)-set(own))))
        if len(set(N)) != len(N): raise MidasError('%s: the pipe goes through one node twice.' % q.name)
        gap = [(a, c) for a, c in zip(N, N[1:]) if frozenset((a, c)) not in edge]
        if gap: raise MidasError('%s: nodes %d and %d are not the two ends of an element edge.' % (q.name, *gap[0]))
        if q.name in {r.get('NAME') for r in p.now('HPCE').values()}: raise MidasError('Pipe %s is in the model already.' % q.name)
        p.add('HPCE', {'NAME': q.name, 'DIAMETER': q.diameter, 'COEF': r6(q.convection*3.6), 'HEAT': r6(4.187*1000/9.806), 'DENSITY': 9.806, 'TEMPER': q.water_temperature, 'FLOW_RATE': q.flow, 'START_STAGE': q.first_stage, 'END_STAGE': q.last_stage, 'START_TIME': q.start_hour, 'END_TIME': q.end_hour, 'ITEMS': N})
        v = q.flow/3600/(math.pi*q.diameter**2/4); p.info.setdefault('pipes', {})[q.name] = {'nodes': len(N), 'length_m': r6(sum(np.linalg.norm(X[a]-X[c]) for a, c in zip(N, N[1:]))), 'water_speed_m_s': round(v, 3), 'heat_taken_per_degree_kW': round(q.flow/3600*1000*4.187, 3)}
        if v < .3: p.warn.append('%s: the water runs with %.2f m/s only; below about 0.6 m/s the flow is weak and the convection is lower than for a full stream.' % (q.name, v))
    p.warn.append('Units sent: specific heat in kJ/(kN C), density in kN/m3, convection in kJ/(m2 h C), flow in m3/h, as in midas_hydration_heat. Not proven on a real Civil NX: open one pipe in MIDAS and compare the units before the analysis.')
r_ = lambda P: '(%s)' % ', '.join('%g' % round(float(x), 3) for x in P)
def heat_graph(p, nums, parts, elements):
    c = {'x': 0, 'y': 1, 'z': 2, 'largest': 3, 'P1': 4, 'P2': 5, 'P3': 6}; L = A.numbers(p, nums, 'ELEM' if elements else 'NODE'); E = p.have('ELEM'); solid = {i for i, r in E.items() if r.get('TYPE') == 'SOLID'}; inside = {str(n) for i in solid for n in nodes(E[i])}; bad = [n for n in L if str(n) not in (solid if elements else inside)]
    if bad: raise MidasError('%s %s: only solid elements have these results.' % ('Elements' if elements else 'Nodes', some(bad)))
    have = {(r.get('TYPE') or 0, r.get('NODE_KEY'), r.get('ELEM_KEY'), r.get('COMP')) for r in p.have('HHND').values()}; k = 0
    for n in L:
        for x in parts:
            q = (int(elements), 0 if elements else n, n if elements else 0, c[x])
            if q in have: k += 1; continue
            p.add('HHND', {'NAME': '%s%d - %s' % ('E' if elements else 'N', n, {'x': 'X', 'y': 'Y', 'z': 'Z', 'largest': 'Max'}.get(x, x)), 'TYPE': q[0], 'NODE_KEY': q[1], 'ELEM_KEY': q[2], 'COMP': q[3]})
    if k: p.notes.append('%d graphs were in the model already.' % k)
    p.notes.append('MIDAS draws temperature, stress and allowable stress over time for these places after the heat of hydration analysis (Results > Heat of Hydration > Graph).')

# ------------------------------------------------------------------ mass, notional size, axes, temperature
class Mass(Strict): nodes: Nums; mass: Annotated[tuple[Zero, Zero, Zero], Field(description='At each node in X, Y, Z in tonnes (1 t = 1 kN s2/m = 9.806 kN of weight)')]; rotational: Annotated[tuple[Zero, Zero, Zero], Field(description='About X, Y, Z, t m2')] = (0, 0, 0)
def nodal_mass(p, L, add):
    p.unit(); t = np.zeros(3); N = []
    for q in L:
        if not any(q.mass+q.rotational): raise MidasError('A mass has only zeros.')
        for n in A.numbers(p, q.nodes, 'NODE'):
            v = dict(zip(('mX', 'mY', 'mZ', 'rmX', 'rmY', 'rmZ'), q.mass+q.rotational)); o = p.have('NMAS').get(str(n)); N.append(n); t += q.mass
            if o and add: v = {k: r6(x+float(o.get(k) or 0)) for k, x in v.items()}
            elif o and any(o.values()): p.warn.append('Node %d had a mass already; it is replaced.' % n)
            p.change('NMAS', n, v) if o else p.add('NMAS', v, n)
    once('Nodes', N); p.info['mass_t'] = dict(zip('XYZ', map(r6, t))); s = next(iter(p.have('STYP').values()), {})
    if s.get('bSELFWEIGHT') or p.have('LTOM'): p.warn.append('The model turns self weight or loads into mass as well. Make sure that nothing is counted twice.')
class Notional(Strict):
    elements: Nums; notional_size: Annotated[Optional[float], Field(gt=0, le=20, description='h0 = 2 Ac/u in m')] = None; volume_surface: Annotated[Optional[float], Field(gt=0, le=10, description='V/S in m')] = None
    @model_validator(mode='after')
    def ok(self):
        if self.notional_size and self.volume_surface: raise ValueError('give notional_size or volume_surface, or none of them')
        return self
def around(s):
    """2 A / u of a section record, all faces drying; None when the outline is not in the record"""
    q = s.get('SECT_BEFORE') or {}; i = q.get('SECT_I') or {}; v = i.get('vSIZE') or []
    if s.get('SECTTYPE') == 'PSC' and i.get('OUTER_POLYGON'):
        P = lambda k: [[(x['X'], x['Y']) for x in h['VERTEX']] for h in i.get(k) or []]; g = b.props(P('OUTER_POLYGON'), P('INNER_POLYGON')); return 2*g['A']/g['perimeter']
    if s.get('SECTTYPE') == 'DBUSER' and q.get('SHAPE') == 'SB' and len(v) > 1 and v[0] and v[1]: return v[0]*v[1]/(v[0]+v[1])
    if s.get('SECTTYPE') == 'DBUSER' and q.get('SHAPE') == 'SR' and v and v[0]: return v[0]/2
def notional(p, L):
    p.unit(); E = p.have('ELEM'); N = []; own = {}
    for q in L:
        for e in A.numbers(p, q.elements):
            r = E[str(e)]; N.append(e); h = q.notional_size or q.volume_surface
            if not h:
                k = str(r.get('SECT')); plate = r.get('TYPE') in checks.PLANE; h = float(p.have('THIK').get(k, {}).get('T_IN') or 0) if plate else around(p.have('SECT').get(k, {}))
                if not h: raise MidasError('Element %d: the outline of section %s is not in the record. Give notional_size.' % (e, k))
                own['thickness '+k if plate else 'section '+k] = r6(h)
            v = {'TYPE': 'VSR' if q.volume_surface else 'NSM', 'H_VS': r6(h)}; p.change('EDMP', e, v) if str(e) in p.have('EDMP') else p.add('EDMP', v, e)
    once('Elements', N); p.info['elements'] = len(N)
    if own: p.info['calculated_h0_m'] = own; p.notes.append('Calculated h0 = 2 Ac/u with all outer faces drying (holes not), plates with both faces. Give notional_size where a face is covered, for example by the deck slab.')
class Axes(Strict):
    nodes: Nums; angles: Annotated[Optional[Vec], Field(description='Degrees about global X, Y, Z')] = None; heading: Annotated[Optional[float], Field(ge=-360, le=360, description='Local x is horizontal and turned by so many degrees from global X; for skew supports')] = None
    x: Annotated[Optional[Vec], Field(description='Direction of local x')] = None; y: Annotated[Optional[Vec], Field(description='With x: a direction in the local xy plane. Empty = horizontal')] = None; along: Annotated[Optional[int], Field(description='Line element: local x of the node along this element, horizontal part')] = None
    @model_validator(mode='after')
    def ok(self):
        if sum(v is not None for v in (self.angles, self.heading, self.x, self.along)) != 1 or self.y and not self.x: raise ValueError('give exactly one of angles, heading, x (with y if wanted), along')
        return self
def node_axes(p, L):
    p.unit(); N = []
    for q in L:
        v = None
        if q.along is not None:
            r = p.have('ELEM').get(str(q.along))
            if not r or r.get('TYPE') not in checks.LINE: raise MidasError('Element %d is no line element of the model.' % q.along)
            d = xyz(p, nodes(r)[1])-xyz(p, nodes(r)[0])
            if np.hypot(*d[:2]) < 1e-6: raise MidasError('Element %d is vertical: give x and y.' % q.along)
            a = [0, 0, r6(math.degrees(math.atan2(d[1], d[0])))]
        elif q.heading is not None: a = [0, 0, q.heading]
        elif q.angles: a = q.angles
        else:
            x = np.array(q.x, float); y = np.array(q.y, float) if q.y else np.cross([0, 0, 1], x)
            if np.linalg.norm(x) < 1e-9 or np.linalg.norm(np.cross(x, y)) < 1e-9*max(1, np.linalg.norm(x)): raise MidasError('x and y must be two different directions; for a vertical x give y.')
            x = x/np.linalg.norm(x); y = y-(y@x)*x; y = y/np.linalg.norm(y); v = [r6(c) for c in (*x, *y)]
        R = {'iMETHOD': 3, **dict(zip(('V1X', 'V1Y', 'V1Z', 'V2X', 'V2Y', 'V2Z'), v))} if v else {'iMETHOD': 1, 'ANGLE_X': a[0], 'ANGLE_Y': a[1], 'ANGLE_Z': a[2]}
        for n in A.numbers(p, q.nodes, 'NODE'): N.append(n); p.change('SKEW', n, R) if str(n) in p.have('SKEW') else p.add('SKEW', R, n)
    once('Nodes', N); held = [n for n in N if any(str(n) in p.have(t) for t in ('CONS', 'NSPR'))]
    if held: p.warn.append('Nodes %s have supports or springs: these now act along the local axes, and the reactions can be read in local axes.' % some(held))
    if any(q.angles and sum(map(bool, q.angles)) > 1 for q in L): p.warn.append('With turns about more than one axis the order of the turns matters. Look at the axes in MIDAS (Display > Node > Node Local Axis), or give x and y.')
    if any(str(n) in p.have('CNLD') for n in N): p.notes.append('Nodal loads stay in global directions.')
class Warmth(Strict):
    case: Name; temperature: Annotated[float, Field(ge=-200, le=1500, description='Final temperature, C')]; elements: Optional[Nums] = None; nodes: Optional[Nums] = None; load_group: str = ''
    @model_validator(mode='after')
    def ok(self):
        if (self.elements is None) == (self.nodes is None): raise ValueError('give elements or nodes')
        return self
def warmth(p, L):
    p.unit(); s = next(iter(p.have('STYP').values()), {}); t0 = float(s.get('TEMP') or 0); old = {t: {(k, x.get('LCNAME')) for k, r in p.have(t).items() for x in r.get('ITEMS') or []} for t in ('ETMP', 'NTMP')}; seen = set(); k = 0
    for q in L:
        t = 'ETMP' if q.elements else 'NTMP'; p.case(q.case, 'T', 'Temperature'); p.group('LDGR', q.load_group) if q.load_group else None
        for n in A.numbers(p, q.elements or q.nodes, 'ELEM' if q.elements else 'NODE'):
            if (str(n), q.case) in old[t] or (t, n, q.case) in seen: raise MidasError('%s %d has a temperature in case %s already.' % ('Element' if q.elements else 'Node', n, q.case))
            seen.add((t, n, q.case)); p.item(t, n, {'LCNAME': q.case, 'GROUP_NAME': q.load_group, 'TEMP' if q.elements else 'TEMPER': q.temperature}); k += 1
    p.info.update(values=k, initial_temperature_of_the_model=t0, change_C={q.case+(' elements ' if q.elements else ' nodes ')+(q.elements or q.nodes)[:30]: r6(q.temperature-t0) for q in L[:20]})
    p.notes.append('MIDAS takes these as final temperatures; the strain comes from the difference to the initial temperature of the structure type (now %g C). Between nodes with different temperatures it takes a straight line.' % t0)

# ------------------------------------------------------------------ earthquake at each support
class Excite(Strict):
    nodes: Nums; case: str; x: Annotated[Optional[str], Field(description='Record along global X (or along angle)')] = None; y: Optional[str] = None; z: Optional[str] = None; scale: tuple[float, float, float] = (1, 1, 1); arrival: Annotated[Optional[tuple[Zero, Zero, Zero]], Field(description='Delay in s in X, Y, Z')] = None; angle: Annotated[float, Field(ge=-360, le=360)] = 0
class Wave(Strict): speed: Annotated[float, Field(gt=10, le=10000, description='Apparent speed of the wave, m/s')]; heading: Annotated[float, Field(ge=-360, le=360, description='Direction in which it runs, degrees from global X')] = 0
def support_motion(p, R, C, L, wave, modes, mass_cases):
    p.unit(); dt = analysis.records(p, R); have = {r.get('NAME') for r in p.now('THFC').values()}
    for c in C: analysis.timecase(p, c)
    T = {(r.get('COMMON') or {}).get('NAME') for r in p.now('THIS').values()}; use = {}
    for q in L:
        F = [q.x, q.y, q.z]; bad = [f for f in F if f and f not in have]
        if q.case not in T: raise MidasError('No time history case %s. Give it in cases.' % q.case)
        if bad or not any(F): raise MidasError('%s: %s' % (q.case, 'no record named '+', '.join(bad) if bad else 'give at least one record (x, y or z)'))
        if wave and q.arrival: raise MidasError('Give either wave or arrival, not both.')
        for n in A.numbers(p, q.nodes, 'NODE'): use.setdefault(q.case, []).append((n, q))
    for c, M in use.items():
        once('Case %s: nodes' % c, [n for n, _ in M]); d = np.array([math.cos(math.radians(wave.heading)), math.sin(math.radians(wave.heading))]) if wave else None; S = {n: float(xyz(p, n)[:2]@d) for n, _ in M} if wave else {}; s0 = min(S.values(), default=0); late = {}
        for n, q in M:
            t = (r6((S[n]-s0)/wave.speed),)*3 if wave else q.arrival or (0, 0, 0); late[n] = max(t); r = {'LCNAME': c, 'ANGLE': q.angle}
            if any(x.get('LCNAME') == c for x in (p.have('THMS').get(str(n)) or {}).get('ITEMS') or []): raise MidasError('Node %d has a motion in case %s already.' % (n, c))
            for k, f, s, a in zip('XYZ', (q.x, q.y, q.z), q.scale, t): r.update({'FUNC'+k: f or '', 'SCALE'+k: s if f else 1, 'ATIME'+k: a if f else 0})
            p.item('THMS', n, r)
        held = {k for k in p.have('CONS')} | {k for k in p.have('NSPR')}; free = [n for n, _ in M if str(n) not in held]; rest = [int(k) for k in p.have('CONS') if int(k) not in S and int(k) not in {n for n, _ in M}]
        if free: p.warn.append('%s: nodes %s have no support, so nothing holds the given motion there.' % (c, some(free)))
        if rest: p.warn.append('%s: supports %s get no motion and stand still.' % (c, some(rest)))
        if c in {r.get('NAME') for r in p.now('THGA').values()}: p.warn.append('%s: the case has a ground acceleration for the whole model as well; the earthquake would count twice.' % c)
        p.info.setdefault('cases', {})[c] = {'supports': len(M), 'last_arrival_s': r6(max(late.values()))}
        e = next((x['COMMON'] for x in p.now('THIS').values() if (x.get('COMMON') or {}).get('NAME') == c)); top = max((q_.points[-1][0] for q_ in R), default=0)
        if top and float(e.get('ENDTIME') or 0) < top+max(late.values())-1e-6: p.warn.append('%s: the analysis ends at %g s, before the last support has felt the whole record (%g s).' % (c, e.get('ENDTIME'), r6(top+max(late.values()))))
    analysis.timemass(p, C, modes, mass_cases); p.notes += ['Every record must be an acceleration in g. Look in the MIDAS manual (Multiple Support Excitation) which analysis methods accept it before you use the results.', 'Displacements include the movement of the supports: member forces come from the differences.']

# ------------------------------------------------------------------ solids between faces, mesh files
def jac(P):
    """Smallest Jacobian at the corners of an 8 node solid (positive = right way round)"""
    n = ((1, 3, 4), (2, 0, 5), (3, 1, 6), (0, 2, 7), (7, 5, 0), (4, 6, 1), (5, 7, 2), (6, 4, 3)); return min(np.linalg.det(np.array([P[j]-P[i] for j in n[i]])) for i in range(8))
def curve(P, k, n, smooth):
    """Points between the stations P (list of arrays), n pieces from station k to k+1; straight or as a smooth curve through all of them"""
    a, c = P[k], P[k+1]
    if not smooth or len(P) < 3: return [a+(c-a)*i/n for i in range(n+1)]
    m0 = (P[k+1]-P[k-1])/2 if k else (4*P[1]-3*P[0]-P[2])/2; m1 = (P[k+2]-P[k])/2 if k+2 < len(P) else (3*P[-1]-4*P[-2]+P[-3])/2; o = []
    for i in range(n+1): t = i/n; o.append((2*t**3-3*t*t+1)*a+(t**3-2*t*t+t)*m0+(3*t*t-2*t**3)*c+(t**3-t*t)*m1)
    return o
def merged(p, B):
    """Node at a point, an existing one if it is there"""
    X = {tuple(np.round(xyz(p, n), 3)+0.0): int(n) for n in p.have('NODE')}; p.info['joined_nodes'] = 0; seen = set(X.values())
    def at(P):
        q = tuple(np.round(np.array(P, float), 3)+0.0)
        if q not in X: X[q] = B.node(P)
        elif X[q] in seen: seen.discard(X[q]); p.info['joined_nodes'] += 1
        return X[q]
    return at
def loft_solid(p, faces, across, along, smooth, material, group):
    """Solid of 8 node elements through faces with the same number of corners. Four corners: a grid; else a star of four sided parts round the middle"""
    p.unit(); F = [[np.array(x, float) for x in f] for f in faces]; m = len(F[0]); B = b.Build(p); mt = b.mat(p, material); at = merged(p, B)
    if any(len(f) != m for f in F) or m < 3: raise MidasError('Every face needs the same number of corners, at least 3, in the same order.')
    if len(along) not in (1, len(F)-1): raise MidasError('along: one number for all, or one for each part between two faces (%d).' % (len(F)-1))
    along = along*(len(F)-1) if len(along) == 1 else along
    def quads(f):
        if m == 4: return [f]
        c = sum(f)/m; mid = [(f[i]+f[(i+1) % m])/2 for i in range(m)]; return [[f[i], mid[i], c, mid[i-1]] for i in range(m)]
    st = []                                                                      # all levels: list of quads with corner points
    for k in range(len(F)-1):
        C = [curve([f[j] for f in F], k, along[k], smooth) for j in range(m)]; st += [[C[j][i] for j in range(m)] for i in range(along[k]+(k == len(F)-2))]
    n = across; k = len(st)-1; total = (1 if m == 4 else m)*n*n*k
    if total > 20000: raise MidasError('%d solids would be made; the limit here is 20000.' % total)
    G = []
    for f in st:
        L = []
        for a, b_, c, d in quads(f): L.append([[a*(1-u)*(1-v)+b_*u*(1-v)+c*u*v+d*(1-u)*v for u in np.linspace(0, 1, n+1)] for v in np.linspace(0, 1, n+1)])
        G.append(L)
    pts = lambda i, q, x, y: [G[z][q][y+v][x+u] for z in (i, i+1) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]; sgn = 1 if jac(pts(0, 0, 0, 0)) > 0 else -1; V = 0; worst = 1e9
    for i in range(k):
        for q in range(len(G[0])):
            for y in range(n):
                for x in range(n):
                    P = pts(i, q, x, y); P = P if sgn > 0 else [P[j] for j in (0, 3, 2, 1, 4, 7, 6, 5)]; j = jac(P); v = checks.solid(P); worst = min(worst, j)
                    if j <= 1e-9: raise MidasError('The shape folds or is flat near %s. Give the corners of every face in the same order and turning sense, and convex faces.' % r_(sum(P)/8))
                    V += v; N = [at(z) for z in P]; e = B.e; p.add('ELEM', {'TYPE': 'SOLID', 'MATL': mt, 'SECT': 0, 'NODE': N}, e); B.e += 1; B.put(group, N, [e])
    B.done(); p.info.update(solids=total, volume_m3=r6(V))
KIND = {1: ('line', 2), 2: ('triangle', 3), 3: ('quadrangle', 4), 4: ('tetrahedron', 4), 5: ('hexahedron', 8), 6: ('prism', 6), 7: ('pyramid', 5), 15: ('point', 1)}
def read_msh(path):
    """{node: xyz}, [(type, nodes)] of a text file of Gmsh, version 2.2 or 4.1"""
    if not path.lower().endswith('.msh') or not os.path.isfile(path): raise MidasError('No .msh file there: '+path)
    if os.path.getsize(path) > 80e6: raise MidasError('The file is larger than 80 MB.')
    with open(path, 'rb') as f: raw = f.read()
    try: L = raw.decode('ascii').split('\n')
    except UnicodeDecodeError: raise MidasError('This is a binary mesh file. Save it in Gmsh as text (ASCII), version 2.2 or 4.1.')
    S = {}; k = None
    for l in map(str.strip, L):
        if l.startswith('$End'): k = None
        elif l.startswith('$'): k = l[1:]; S[k] = []
        elif k and l: S[k].append(l.split())
    try:
        ver, typ = float(S['MeshFormat'][0][0]), int(S['MeshFormat'][0][1]); N, E, n, e = {}, [], S['Nodes'], S['Elements']
        if typ: raise MidasError('This is a binary mesh file. Save it in Gmsh as text (ASCII).')
        if 2 <= ver < 3:
            N = {int(q[0]): tuple(map(float, q[1:4])) for q in n[1:1+int(n[0][0])]}
            for q in e[1:1+int(e[0][0])]: E.append((int(q[1]), [int(x) for x in q[3+int(q[2]):]]))
        elif 4.1 <= ver < 5:
            i = 1
            for _ in range(int(n[0][0])):
                c = int(n[i][3]); ids = [int(q[0]) for q in n[i+1:i+1+c]]; N.update({t: tuple(map(float, q[:3])) for t, q in zip(ids, n[i+1+c:i+1+2*c])}); i += 1+2*c
            i = 1
            for _ in range(int(e[0][0])):
                t, c = int(e[i][2]), int(e[i][3]); E += [(t, [int(x) for x in q[1:]]) for q in e[i+1:i+1+c]]; i += 1+c
        else: raise MidasError('Version %g of the mesh format is not read. Save it in Gmsh as version 2.2 or 4.1.' % ver)
        want = [int(q[0][0 if ver < 3 else 1]) for q in (n, e)]
        if [len(N), len(E)] != want: raise ValueError('count')
    except (KeyError, IndexError, ValueError) as x: raise MidasError('The mesh file is damaged or cut off (%s).' % type(x).__name__)
    if any(not np.isfinite(v).all() for v in N.values()) or any(set(q)-set(N) for _, q in E): raise MidasError('The mesh file is damaged: an element names a node that is not there.')
    return N, E
def mesh_file(p, path, what, scale, move, material, thickness, group):
    p.unit(); N, E = read_msh(path); want = {'solids': (4, 5, 6), 'plates': (2, 3)}[what]; hard = {KIND.get(t, ('elements with middle nodes (type %d)' % t,))[0] for t, _ in E if t == 7 or t not in KIND}
    if hard: raise MidasError('The file has %s, which are not read. Mesh it again with first order elements, without pyramids.' % ', '.join(sorted(hard)))
    L = [(t, q) for t, q in E if t in want]
    if not L: raise MidasError('The file has no %s.' % what)
    if len(L) > 30000: raise MidasError('%d elements; the limit here is 30000. Use a coarser mesh.' % len(L))
    if (what == 'plates') != (thickness is not None): raise MidasError('thickness goes with plates, and only there.')
    B = b.Build(p); at = merged(p, B); m = b.mat(p, material); th = b.thick(p, thickness) if thickness else 0; X = {n: np.array(N[n])*scale+np.array(move, float) for _, q in L for n in q}; V = 0; count = {}
    for t, q in L:
        P = [X[n] for n in q]; v = checks.area(P) if what == 'plates' else checks.solid(P)
        if what == 'solids':
            up = np.linalg.det(np.array([P[1]-P[0], P[2]-P[0], P[3]-P[0]])) if t == 4 else np.linalg.det(np.array([P[1]-P[0], P[2]-P[0], P[3]-P[0]])) if t == 6 else jac(P)
            if up < 0: q = {4: [0, 2, 1, 3], 6: [0, 2, 1, 3, 5, 4], 5: [0, 3, 2, 1, 4, 7, 6, 5]}[t]; P = [P[i] for i in q]; ns = [at(x) for x in P]
            else: ns = [at(x) for x in P]
        else: ns = [at(x) for x in P]
        if v < 1e-12 or len(set(ns)) != len(ns): raise MidasError('Element at %s is flat, or smaller than 1 mm. Is the scale right?' % r_(sum(P)/len(P)))
        V += v; count[KIND[t][0]] = count.get(KIND[t][0], 0)+1
        if what == 'plates': B.plate(ns, m, th, group)
        else: e = B.e; p.add('ELEM', {'TYPE': 'SOLID', 'MATL': m, 'SECT': 0, 'NODE': ns}, e); B.e += 1; B.put(group, ns, [e])
    B.done(); Y = np.array(list(X.values())); p.info.update(elements=count, **{'volume_m3' if what == 'solids' else 'area_m2': r6(V)}, from_=[r6(x) for x in Y.min(0)], to=[r6(x) for x in Y.max(0)])
    if (Y.max(0)-Y.min(0)).max() > 500: p.warn.append('The part is more than 500 m large. If the file is in mm, give scale 0.001.')
    if what == 'solids' and 'tetrahedron' in count: p.warn.append('Tetrahedra with 4 nodes are too stiff in bending: use a fine mesh with several over the thickness, or hexahedra, and check with half the size.')

# ------------------------------------------------------------------ crossing members, plates between lines
def crossings(p, nums, tol, group):
    p.unit(); E = p.have('ELEM'); L = A.numbers(p, nums); X = {tuple(np.round(xyz(p, n), 3)+0.0): int(n) for n in p.have('NODE')}; B = b.Build(p); cuts, made, same, end = {}, set(), [], []
    if any(E[str(i)].get('TYPE') not in checks.LINE for i in L): raise MidasError('Only line elements can be joined here.')
    if len(L) < 2 or len(L) > 5000: raise MidasError('Give 2 to 5000 elements.')
    N = [nodes(E[str(i)])[:2] for i in L]; P = np.array([xyz(p, n[0]) for n in N]); D = np.array([xyz(p, n[1]) for n in N])-P; l = np.linalg.norm(D, axis=1); lo, hi = np.minimum(P, P+D)-tol, np.maximum(P, P+D)+tol
    for i in range(len(L)-1):
        J = i+1+np.nonzero(((lo[i] <= hi[i+1:]) & (hi[i] >= lo[i+1:])).all(1))[0]
        for j in J:
            u, v, w = D[i], D[j], P[i]-P[j]; a, c, d, e, f = u@u, u@v, v@v, u@w, v@w; q = a*d-c*c
            if q < 1e-10*a*d:                                                    # parallel: do they lie on each other?
                if np.linalg.norm(np.cross(w, u))/l[i] < tol:
                    s = sorted(((P[j]-P[i])@u/a, (P[j]+v-P[i])@u/a))
                    if min(1, s[1])-max(0, s[0]) > tol/l[i]: same.append((L[i], L[j]))
                continue
            t, s = min(1, max(0, (c*f-d*e)/q)), 0; s = min(1, max(0, (c*t+f)/d)); t = min(1, max(0, (c*s-e)/a)); A1, A2 = P[i]+t*u, P[j]+s*v
            if np.linalg.norm(A1-A2) > tol: continue
            k1, k2 = [None if z*k > tol and (1-z)*k > tol else M[0] if z*k <= tol else M[1] for z, k, M in ((t, l[i], N[i]), (s, l[j], N[j]))]
            if k1 and k2:
                if k1 != k2: end.append((k1, k2))
                continue
            n = k1 or k2
            if not n:
                key = tuple(np.round((A1+A2)/2, 3)+0.0); n = X.get(key) or X.setdefault(key, B.node((A1+A2)/2))
            made.add(n)
            if not k1: cuts.setdefault(L[i], {})[n] = t
            if not k2: cuts.setdefault(L[j], {})[n] = s
    if same: raise MidasError('Elements %d and %d lie on each other (and %d more such pairs). Delete one of each first.' % (*same[0], len(same)-1))
    if end: p.warn.append('Nodes %d and %d lie at the same place but are two nodes (%d such pairs): merge them in MIDAS, or the members stay apart.' % (*end[0], len(set(end))))
    p.info['joints'] = len(made)
    if not cuts: p.notes.append('These elements cross nowhere between their nodes: nothing to do.'); return
    C = {i: sorted((r6(t), n) for n, t in q.items()) for i, q in cuts.items()}; A.divide(p, ' '.join(map(str, C)), 0, C); p.info['joint_nodes'] = checks.some(sorted(made)); p.notes.append('The members are now rigidly joined at these nodes. Where they only pass each other in reality, do not use this.')
    if group: B.put(group, made); B.done()
def ordered(p, s):
    """Nodes of one line, in order: as given in the text, or along the line elements of a group, or along its longest direction"""
    g = next((r for r in p.have('GRUP').values() if r.get('NAME') == s.strip()), None); L = A.numbers(p, s, 'NODE')
    if not g: return L
    link = {}; [link.setdefault(x, set()).add(y) for i in g.get('E_LIST') or [] for q in [p.have('ELEM')[str(i)]] if q.get('TYPE') in checks.LINE for a, c in [nodes(q)[:2]] for x, y in ((a, c), (c, a))]
    ends = [n for n in link if len(link[n]) == 1]
    if set(link) == set(L) and len(ends) == 2 and all(len(v) < 3 for v in link.values()):
        o = [min(ends)]
        while len(o) < len(L):
            nx = [x for x in link[o[-1]] if x not in o]
            if not nx: break
            o.append(nx[0])
        if len(o) == len(L): return o
    P = np.array([xyz(p, n) for n in L]); d = np.linalg.svd(P-P.mean(0))[2][0]; return [n for _, n in sorted(zip(P@d, L))]
def loft_plates(p, lines, between, smooth, closed, material, thickness, group):
    p.unit(); L = [ordered(p, s) for s in lines]; m = len(L[0]); B = b.Build(p); mt = b.mat(p, material); th = b.thick(p, thickness); X = lambda n: xyz(p, n)
    if any(len(l) != m for l in L): raise MidasError('Every line needs the same number of nodes; there are %s.' % ', '.join(str(len(l)) for l in L))
    if m < 2 or closed and m < 3: raise MidasError('A line needs at least 2 nodes (3 when closed).')
    if len({n for l in L for n in l}) != m*len(L): raise MidasError('A node stands in two lines.')
    for i in range(1, len(L)):                                                   # turn a line that runs the other way
        d = lambda l: sum(np.linalg.norm(X(a)-X(c)) for a, c in zip(L[i-1], l))
        if not closed and d(L[i][::-1]) < d(L[i])-1e-6: L[i].reverse(); p.notes.append('Line %d was given the other way round and was turned.' % (i+1))
    at = merged(p, B); R = []
    for k in range(len(L)-1):
        C = [curve([X(l[j]) for l in L], k, between, smooth) for j in range(m)]
        for i in range(between): R.append(L[k] if i == 0 else [at(C[j][i]) for j in range(m)])
    R.append(L[-1]); S = 0; bent = 0; Q = p.now('NODE'); G = lambda n: np.array([float(Q[str(n)][c]) for c in 'XYZ'])
    for a, c in zip(R, R[1:]):
        for j in range(m if closed else m-1):
            n = [a[j], a[(j+1) % m], c[(j+1) % m], c[j]]; P = [G(x) for x in n]; s = checks.area(P); S += s
            if s < 1e-9: raise MidasError('The lines meet or cross near %s: a plate has no area.' % r_(P[0]))
            w = np.cross(P[2]-P[0], P[3]-P[1]); bent = max(bent, abs((P[1]-P[0])@w)/np.linalg.norm(w)/math.sqrt(s)); B.plate(n, mt, th, group)
    B.done(); p.info.update(plates=len(p.new['ELEM']), area_m2=r6(S))
    if bent > .05: p.warn.append('Some plates are twisted (corner out of plane by %.0f %% of the size). Take more plates between the lines.' % (bent*100))

# ------------------------------------------------------------------ soft selection, cutting lines
FALL = {'linear': lambda q: 1-q, 'parabolic': lambda q: 1-q*q, 'smooth': lambda q: 1-3*q*q+2*q**3}
class SoftLoad(Strict): case: Name; type: Annotated[str, Field(pattern=r'^[A-Z]{1,5}$', description='MIDAS type of the load case, such as L')]; force: Annotated[Vec, Field(description='kN at the centre; the others get the share of their weight')]; total: Annotated[bool, Field(description='true: force is the sum over all nodes, shared by weight')] = False; load_group: str = ''
def soft(p, centre_nodes, points, radius, fall, within):
    N = A.numbers(p, within, 'NODE') if within else [int(n) for n in p.have('NODE')]; C = [xyz(p, n) for n in (A.numbers(p, centre_nodes, 'NODE') if centre_nodes else [])]+[np.array(q, float) for q in points]
    if not C: raise MidasError('Give centre nodes or points.')
    if not N: raise MidasError('The model has no nodes.')
    X = np.array([xyz(p, n) for n in N]); d = np.min([np.linalg.norm(X-c, axis=1) for c in C], axis=0); return sorted(((n, round(float(FALL[fall](x/radius)), 4)) for n, x in zip(N, d) if x <= radius), key=lambda q: (-q[1], q[0]))
def soft_load(p, W, q):
    p.unit(); s = sum(w for _, w in W); W = [(n, w) for n, w in W if w > 1e-6]; f = np.array(q.force, float)
    if not W or not f.any(): raise MidasError('No node with a weight, or the force is zero.')
    p.case(q.case, q.type); p.group('LDGR', q.load_group) if q.load_group else None; T = np.zeros(3)
    for n, w in W: v = f*w/(s if q.total else 1); T += v; p.item('CNLD', n, {'LCNAME': q.case, 'GROUP_NAME': q.load_group, 'FX': r6(v[0]), 'FY': r6(v[1]), 'FZ': r6(v[2]), 'MX': 0, 'MY': 0, 'MZ': 0})
    p.info.update(nodes=len(W), total_kN=[r6(x) for x in T])
class CutLine(Strict): name: Name; start: Vec; end: Vec; show: Annotated[Literal['normal', 'in_plane'], Field(description='Draws the diagram out of the plates or in their plane')] = 'normal'
class CutPlane(Strict): name: Name; points: Annotated[list[Vec], Field(min_length=3, max_length=3)]; show: Literal['normal', 'in_plane'] = 'normal'
def cutting(p, lines, planes, colour):
    p.unit(); E = [nodes(r) for r in p.have('ELEM').values() if r.get('TYPE') in checks.PLANE]
    if not E: raise MidasError('The model has no plates to cut.')
    if not lines and not planes: raise MidasError('Give lines or planes.')
    Q = {n: xyz(p, n) for e in E for n in e}; T = np.array([[Q[e[i]] for i in t] for e in E for t in ([(0, 1, 2)]+([(0, 2, 3)] if len(e) > 3 else []))]); own = np.array([i for i, e in enumerate(E) for _ in range(len(e)-2)]); col = dict(zip('RGB', colour))
    names = {t: {r.get('NAME') for r in p.have(t).values()} for t in ('CUTL', 'CLWP')}
    for q, t in [(x, 'CUTL') for x in lines]+[(x, 'CLWP') for x in planes]:
        if q.name in names[t]: raise MidasError('%s "%s" is in the model already.' % ('Cutting line' if t == 'CUTL' else 'Cutting plane', q.name))
        names[t].add(q.name)
    for q in lines:
        a, c = np.array(q.start, float), np.array(q.end, float)
        if np.linalg.norm(c-a) < 1e-6: raise MidasError('%s: start and end are the same point.' % q.name)
        hit = set()
        for x in np.linspace(0, 1, 201):                                         # which plates lie under the line
            w = a+(c-a)*x; e1, e2, d = T[:, 1]-T[:, 0], T[:, 2]-T[:, 0], w-T[:, 0]; n = np.cross(e1, e2); nn = (n*n).sum(1); u = (np.cross(d, e2)*n).sum(1)/nn; v = (np.cross(e1, d)*n).sum(1)/nn
            hit |= set(own[(np.abs((d*n).sum(1))/np.sqrt(nn) < 1e-3) & (u > -1e-6) & (v > -1e-6) & (u+v < 1+1e-6)].tolist())
        if not hit: p.warn.append('%s: the line touches no plate; it must lie in the middle plane of the plates.' % q.name)
        p.info.setdefault('plates_under_the_line', {})[q.name] = len(hit); p.add('CUTL', {'NAME': q.name, 'DIR': 'NORMAL' if q.show == 'normal' else 'DIR', **{'PT%d%s' % (i, k): r6(x) for i, P in ((1, a), (2, c)) for k, x in zip('XYZ', P)}, **col, 'TYPE': 0})
    for q in planes:
        P = [np.array(x, float) for x in q.points]; n = np.cross(P[1]-P[0], P[2]-P[0])
        if np.linalg.norm(n) < 1e-9: raise MidasError('%s: the three points lie on one line.' % q.name)
        s = {k: (x-P[0])@n/np.linalg.norm(n) for k, x in Q.items()}; k = int(sum(min(s[x] for x in e) <= 1e-6 and max(s[x] for x in e) >= -1e-6 for e in E))
        if not k: p.warn.append('%s: the plane cuts no plate.' % q.name)
        p.info.setdefault('plates_in_the_plane', {})[q.name] = k; p.add('CLWP', {'NAME': q.name, 'DIR': 'NORMAL' if q.show == 'normal' else 'PLANE', **{'PT%d%s' % (i+1, c): r6(x) for i, z in enumerate(P) for c, x in zip('XYZ', z)}, **col})
    p.notes.append('Then midas_result_contours with cutting = {"kind": "line" or "plane", "names": [...]} makes the picture.')
def wall_stiffness(p, L, f, group):
    E = p.have('ELEM')
    if any(E[str(i)].get('TYPE') != 'WALL' for i in L): raise MidasError('wall_stiffness is for WALL elements only; for plates use plate_stiffness.')
    old = [i for i in L if str(i) in p.have('WSSF')]
    if old: raise MidasError('Walls %s have stiffness factors already. Delete them first (table WSSF).' % some(old))
    if group: p.group('BNGR', group)
    r = {'SHEAR': f.get('shear', 1), 'BENDING': f.get('bending', 1)}; more = ('axial', 'torsion', 'out_shear', 'out_bending')
    if any(k in f for k in more): r.update(dict(zip(('AXIAL', 'OUT_TORSION', 'OUT_SHEAR', 'OUT_BENDING'), (f.get(k, 1) for k in more))))
    for i in L: p.item('WSSF', i, dict(r, GROUP_NAME=group))
