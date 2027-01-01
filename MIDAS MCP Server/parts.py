"""More parts for a plan: piers, abutments, footings, piles, tendons, time dependent material, construction stages."""
import math
from typing import Annotated, Literal, Optional, Union
import numpy as np
from pydantic import Field, model_validator
from bridge import Build, Circle, Material, Pos, Rect, Section, Zero, lookup, mat, props, sec, shape, stations, support, thick
from core import Strict
from midas_client import MidasError

# ------------------------------------------------------------------ piers, abutments, foundations
class Soil(Strict): base: Annotated[Literal['fixed', 'footing_springs'], Field(description='footing_springs: one spring in the middle of the footing')]; subgrade_modulus: Annotated[Optional[float], Field(gt=0, description='kN/m3, from the soil report')] = None; length: Annotated[Optional[float], Field(gt=0, description='Footing along the bridge, m')] = None; width: Annotated[Optional[float], Field(gt=0, description='Footing across, m')] = None; horizontal_ratio: Annotated[Optional[float], Field(gt=0, le=2, description='Horizontal / vertical modulus')] = None
class Pier(Strict):
    kind: Literal['pier']; name: Annotated[str, Field(min_length=1, max_length=12)]; x: float; y: float; top: Annotated[float, Field(description='Z of the cap centre line')]; height: Annotated[float, Field(gt=0, description='From cap centre line to footing')]; direction: Annotated[float, Field(description='Direction of the bridge here, degrees from global X')] = 0
    columns: Annotated[int, Field(ge=1, le=12)]; spacing: Annotated[Optional[float], Field(gt=0)] = None; column_section: Union[Section, str]; column_material: Union[Material, str]; cap_section: Union[Section, str]; cap_length: Annotated[float, Field(gt=0, description='Across the bridge, m')]; cap_material: Union[Material, str]; divisions: Annotated[int, Field(ge=1, le=100)] = 6; soil: Soil
    bearing_nodes: Annotated[list[int], Field(description='Lower bearing nodes that stand on this cap. Their own supports must be removed first')] = []
class Wall(Strict): kind: Literal['abutment_wall']; name: Annotated[str, Field(min_length=1, max_length=12)]; x: float; y: float; bottom: float; height: Pos; width: Annotated[float, Field(gt=0, description='Across the bridge, m')]; thickness: Pos; direction: float = 0; material: Union[Material, str]; across: Annotated[int, Field(ge=2, le=100)]; up: Annotated[int, Field(ge=2, le=100)]; earth_side: Annotated[Literal['front', 'back'], Field(description='back: earth pushes along + direction (left abutment). front: against it')]; unit_weight: Annotated[float, Field(gt=0, le=25, description='Backfill, kN/m3')]; pressure_coefficient: Annotated[float, Field(gt=0, le=1.5, description='Ka or K0 of the backfill, from the soil data')]; surcharge_height: Annotated[float, Field(ge=0, le=3, description='Equivalent height of the live load surcharge, m (IRC:6 cl. 214.1.1.3: 1.2)')]
class Raft(Strict): kind: Literal['raft_on_springs']; name: Annotated[str, Field(min_length=1, max_length=12)]; x: float; y: float; z: float; length: Pos; width: Pos; thickness: Pos; direction: float = 0; material: Union[Material, str]; along: Annotated[int, Field(ge=2, le=100)]; across: Annotated[int, Field(ge=2, le=100)]; subgrade_modulus: Annotated[float, Field(gt=0, description='kN/m3')]; horizontal_ratio: Annotated[float, Field(gt=0, le=2)]
class Piles(Strict):
    kind: Literal['pile_group']; name: Annotated[str, Field(min_length=1, max_length=12)]; x: float; y: float; top: Annotated[float, Field(description='Z of the pile tops = underside of the pile cap')]; diameter: Pos; length: Pos; rows_along: Annotated[int, Field(ge=1, le=20)]; rows_across: Annotated[int, Field(ge=1, le=20)]; spacing_along: Zero; spacing_across: Zero; direction: float = 0; material: Union[Material, str]; divisions: Annotated[int, Field(ge=2, le=200)]
    soil_constant: Annotated[float, Field(gt=0, description='nh in kN/m3: horizontal modulus grows as nh x depth (sand); IS 2911')]; tip: Annotated[Literal['fixed_vertical', 'spring'], Field(description='At the pile tip')]; tip_stiffness: Annotated[Optional[float], Field(gt=0, description='kN/m, for tip = spring')] = None; cap_node: Annotated[Optional[int], Field(description='Node that becomes the master of a rigid pile cap. Empty: a new node in the middle')] = None
Sub = Annotated[Union[Pier, Wall, Raft, Piles], Field(discriminator='kind')]
def spring(p, n, k, group): p.group('BNGR', group); p.item('NSPR', n, {'TYPE': 'LINEAR', 'F_S': [False]*6, 'SDR': [round(float(x), 4) for x in k], 'GROUP_NAME': group})
def foot(k, a, b, r): return [k*r*a*b, k*r*a*b, k*a*b, k*a*b**3/12, k*b*a**3/12, k*r*a*b*(a*a+b*b)/12]            # a along X, b along Y
def substructure(p, q):
    p.unit(); B = Build(p); t = math.radians(q.direction); c, s = math.cos(t), math.sin(t); at = lambda u, v, z: (q.x+u*c-v*s, q.y+u*s+v*c, z); nm = q.name+' '; bg = nm+'Base'; m = mat(p, q.material) if hasattr(q, 'material') else None
    if isinstance(q, (Pier, Raft)) and q.direction % 90 and (isinstance(q, Raft) or q.soil.base != 'fixed'): p.warn.append('Soil springs are in global directions; the part is turned by %g degrees, so only equal springs in X and Y are exact.' % q.direction)
    if isinstance(q, Pier):
        if q.columns > 1 and not q.spacing: raise MidasError('Several columns need spacing.')
        if q.columns > 1 and (q.columns-1)*q.spacing > q.cap_length: raise MidasError('The columns stand outside the cap.')
        V = [(i-(q.columns-1)/2)*(q.spacing or 0) for i in range(q.columns)]; X = p.now('NODE'); bear = {}
        held = [n for n in q.bearing_nodes if str(n) in p.now('CONS')]
        if held: raise MidasError('Bearing nodes %s are still supported by themselves. Remove these supports first (midas_db_delete CONS), then make the pier.' % held)
        for n in q.bearing_nodes:
            if str(n) not in X: raise MidasError('Bearing node %d is not in the model.' % n)
            d = np.array([X[str(n)]['X']-q.x, X[str(n)]['Y']-q.y]); v = float(-d[0]*s+d[1]*c); u = float(d[0]*c+d[1]*s); bear[n] = v
            if abs(v) > q.cap_length/2+1e-6 or abs(u) > 3: raise MidasError('Bearing node %d is not over this cap (%.2f m across, %.2f m along).' % (n, v, u))
        Y = sorted({round(v, 4) for v in [-q.cap_length/2, q.cap_length/2]+V+list(bear.values())}); N = {v: B.node(at(0, v, q.top)) for v in Y}; mc, ms = mat(p, q.cap_material), mat(p, q.column_material); kc, _ = sec(p, q.cap_section); ks, _ = sec(p, q.column_section)
        for a, b in zip(Y, Y[1:]): B.line(N[a], N[b], mc, kc, nm+'Cap')
        feet = []
        for v in V:
            C = [N[round(v, 4)]]+[B.node(at(0, v, q.top-q.height*i/q.divisions)) for i in range(1, q.divisions+1)]; feet.append((C[-1], v))
            for a, b in zip(C, C[1:]): B.line(b, a, ms, ks, nm+'Columns', q.direction)
        for n, v in bear.items(): p.group('BNGR', nm+'Rigid'); p.item('RIGD', N[round(v, 4)], {'GROUP_NAME': nm+'Rigid', 'DOF': 111111, 'S_NODE': [n]})
        if q.soil.base == 'fixed': [support(p, f, '1111110', bg) for f, _ in feet]
        else:
            o = q.soil
            if None in (o.subgrade_modulus, o.length, o.width, o.horizontal_ratio): raise MidasError('footing_springs need subgrade_modulus, length, width and horizontal_ratio.')
            f = feet[0][0]
            if q.columns > 1: f = B.node(at(0, 0, q.top-q.height)) if not any(abs(v) < 1e-9 for _, v in feet) else next(n for n, v in feet if abs(v) < 1e-9); p.group('BNGR', nm+'Rigid'); p.item('RIGD', f, {'GROUP_NAME': nm+'Rigid', 'DOF': 111111, 'S_NODE': [n for n, _ in feet if n != f]})
            k = foot(o.subgrade_modulus, o.length, o.width, o.horizontal_ratio); spring(p, f, k, bg); p.info['footing_spring'] = {'node': f, 'Kx Ky Kz Krx Kry Krz': [round(x) for x in k]}
        p.notes.append('Cap and column centre lines meet at the cap centre line; the column inside the cap depth is not stiffened.')
    elif isinstance(q, Wall):
        k = thick(p, q.thickness); N = [[B.node(at(0, (i/q.across-.5)*q.width, q.bottom+q.height*j/q.up)) for i in range(q.across+1)] for j in range(q.up+1)]; ep, ls = p.case((nm+'Earth')[:20], 'EP', 'Earth pressure'), p.case((nm+'Surcharge')[:20], 'LS', 'Live load surcharge') if q.surcharge_height else None
        d = {'back': 1, 'front': -1}[q.earth_side]; dirn, sg = ('GX', c) if abs(c) > .999999 else ('GY', s) if abs(s) > .999999 else (None, 0)
        for g in (ep, ls): p.group('LDGR', g) if g else None
        for j in range(q.up):
            for i in range(q.across):
                e = B.plate([N[j][i], N[j][i+1], N[j+1][i+1], N[j+1][i]], m, k, nm+'Wall'); z = [q.height*(1-j/q.up)]*2+[q.height*(1-(j+1)/q.up)]*2; f = q.pressure_coefficient*q.unit_weight*d
                base = {'CMD': 'PRES', 'ELEM_TYPE': 'PLATE', 'FACE_EDGE_TYPE': 'FACE', 'OPT_PROJECTION': False}; way = {'DIRECTION': dirn} if dirn else {'DIRECTION': 'VECTOR', 'VECTORS': [round(c, 8), round(s, 8), 0]}; f = f*sg if dirn else f
                p.item('PRES', e, dict(base, **way, LCNAME=ep, GROUP_NAME=ep, FORCES=[0]+[round(f*x, 6)+0.0 for x in z]))
                if ls: p.item('PRES', e, dict(base, **way, LCNAME=ls, GROUP_NAME=ls, FORCES=[round(f*q.surcharge_height, 6), 0, 0, 0, 0]))
        for n in N[0]: support(p, n, '1111110', bg)
        p.info['earth_force_kN'] = round(.5*q.pressure_coefficient*q.unit_weight*q.height**2*q.width, 3); p.info['surcharge_force_kN'] = round(q.pressure_coefficient*q.unit_weight*q.surcharge_height*q.height*q.width, 3); p.notes.append('Triangular pressure with its resultant at 1/3 of the height. IRC:6-2017 cl. 214.1.1.1 puts the active dry backfill resultant at 0.42 of the height: check this for the stem design. No water pressure, no earthquake earth pressure. Wall fixed at the bottom.')
    elif isinstance(q, Raft):
        k = thick(p, q.thickness); a, b = q.length/q.along, q.width/q.across; N = [[B.node(at((i/q.along-.5)*q.length, (j/q.across-.5)*q.width, q.z)) for i in range(q.along+1)] for j in range(q.across+1)]
        for j in range(q.across):
            for i in range(q.along): B.plate([N[j][i], N[j][i+1], N[j+1][i+1], N[j+1][i]], m, k, nm+'Raft')
        for j, R in enumerate(N):
            for i, n in enumerate(R): A = a*b*(.5 if i in (0, q.along) else 1)*(.5 if j in (0, q.across) else 1); v = q.subgrade_modulus*A; spring(p, n, [v*q.horizontal_ratio]*2+[v, 0, 0, 0], bg)
        p.info['spring_total_kz'] = round(q.subgrade_modulus*q.length*q.width, 3); p.notes.append('Linear springs also pull. If a load combination gives uplift, the springs must be changed to compression only (NSPR type COMP).')
    else:
        if q.tip == 'spring' and not q.tip_stiffness: raise MidasError('tip = spring needs tip_stiffness.')
        if q.rows_along > 1 and q.spacing_along <= 0 or q.rows_across > 1 and q.spacing_across <= 0: raise MidasError('Give the pile spacing.')
        ks, _ = sec(p, Circle(shape='circle', name=nm+'Pile', diameter=q.diameter)); tops = []; h = q.length/q.divisions
        for i in range(q.rows_along):
            for j in range(q.rows_across):
                u, v = (i-(q.rows_along-1)/2)*q.spacing_along, (j-(q.rows_across-1)/2)*q.spacing_across; C = [B.node(at(u, v, q.top-h*d)) for d in range(q.divisions+1)]; tops.append(C[0])
                for a, b in zip(C, C[1:]): B.line(b, a, m, ks, nm+'Piles')
                for d, n in enumerate(C[1:], 1): z = h*d; w = h if d < q.divisions else h/2; k = q.soil_constant*z*w; spring(p, n, [k, k, 0, 0, 0, 0] if d < q.divisions or q.tip == 'fixed_vertical' else [k, k, q.tip_stiffness, 0, 0, 0], bg)
                if q.tip == 'fixed_vertical': support(p, C[-1], '0010000', bg)
        mid = q.cap_node
        if mid is None: mid = B.node(at(0, 0, q.top)) if not (q.rows_along % 2 and q.rows_across % 2) else tops[len(tops)//2]
        elif str(mid) not in p.now('NODE'): raise MidasError('cap_node %s is not in the model.' % mid)
        p.group('BNGR', nm+'Rigid'); p.item('RIGD', mid, {'GROUP_NAME': nm+'Rigid', 'DOF': 111111, 'S_NODE': [n for n in tops if n != mid]}); p.info.update(piles=len(tops), cap_node=mid); p.notes.append('Horizontal soil springs k = nh x depth x length of pile part; no group reduction and no scour. The pile cap is rigid.')
        if len(tops) == 1: p.new['RIGD'].pop(str(mid)); p.new.pop('RIGD') if not p.new['RIGD'] else None
        p.warn.append('A round pile turns freely about its own axis at the tip; the rigid cap holds the group.' if len(tops) > 1 else 'A single pile can turn about its own axis: hold the rotation at the top.')
    B.done()

# ------------------------------------------------------------------ tendons
class TendonProperty(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20)]; material: Union[Material, str]; strands: Annotated[int, Field(ge=1, le=100)]; strand_area: Annotated[float, Field(gt=0, lt=400, description='mm2, 140 for 15.2 mm')]; duct: Annotated[float, Field(gt=0, lt=400, description='mm')]; strength: Annotated[float, Field(gt=1000, lt=2500, description='fpk, MPa')]; proof: Annotated[float, Field(gt=800, lt=2400, description='fp0.1k, MPa')]
    friction: Annotated[float, Field(ge=0, le=1, description='mu per radian')]; wobble: Annotated[float, Field(ge=0, le=.1, description='k per m')]; slip: Annotated[float, Field(ge=0, le=20, description='Anchorage slip, mm')]; low_relaxation: bool; code: Annotated[Literal['IRC:112', 'IRC:18', 'CEB-FIP 2010', 'CEB-FIP 1990', 'CEB-FIP 1978', 'European', 'Magura', 'none'], Field(description='For the relaxation')] = 'IRC:112'
    relaxation_percent: Annotated[Optional[float], Field(gt=0, le=20, description='CEB-FIP codes only: relaxation after 1000 h from the maker, %')] = None; relaxation_class: Annotated[Optional[Literal['slow', 'mean', 'rapid']], Field(description='CEB-FIP 2010 and European only')] = None; unintended_angle: Annotated[float, Field(ge=0, le=.1, description='CEB-FIP and European only: unintended angle change, rad/m, instead of wobble')] = 0
    @model_validator(mode='after')
    def relax(self):
        ceb = self.code.startswith('CEB'); cl = self.code in ('CEB-FIP 2010', 'European')
        if ceb != (self.relaxation_percent is not None) or cl != (self.relaxation_class is not None): raise ValueError('relaxation_percent goes with the CEB-FIP codes, relaxation_class with CEB-FIP 2010 and European')
        if self.unintended_angle and not (ceb or cl): raise ValueError('unintended_angle goes with CEB-FIP and European only')
        return self
class Cable(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20)]; group: Annotated[str, Field(description='Structure group of the girder, such as "B1 G1"')]; points: Annotated[list[list[float]], Field(min_length=2, max_length=200, description='[x along the girder from its first node, y across, z up from the node line] in m')]; stressed_at: Literal['begin', 'end', 'both']; stress: Annotated[float, Field(gt=100, lt=2000, description='Jacking stress, MPa')]; stage: Annotated[Optional[str], Field(description='Load group for the stressing stage. Empty: the load case name')] = None
class Parabola(Strict): name: Annotated[str, Field(min_length=1, max_length=16)]; group: str; end_z: Annotated[float, Field(description='At both ends, m from the node line')]; middle_z: float; y_end: float = 0; y_middle: float = 0; flat: Annotated[float, Field(ge=0, lt=1, description='Straight middle part as share of the length')] = 0; stressed_at: Literal['begin', 'end', 'both']; stress: Annotated[float, Field(gt=100, lt=2000)]; stage: Optional[str] = None
def chain(p, name):
    """Elements and length of one girder, from end to end"""
    G = p.now('GRUP')[str(lookup(p, 'GRUP', 'NAME', name))]; E = {int(e): [int(x) for x in p.now('ELEM')[str(e)]['NODE'][:2]] for e in G.get('E_LIST') or [] if str(e) in p.now('ELEM')}
    if not E: raise MidasError('Group "%s" has no elements.' % name)
    b = set(x[1] for x in E.values()); first = [e for e, x in E.items() if x[0] not in b]
    if len(first) != 1: raise MidasError('Group "%s" is not one line of elements that run in the same direction (%d starts). Simple spans: make one group per span.' % (name, len(first)))
    nxt = {x[0]: e for e, x in E.items()}; o = [first[0]]
    while E[o[-1]][1] in nxt: o.append(nxt[E[o[-1]][1]])
    if len(o) != len(E): raise MidasError('Group "%s" is not one line of elements.' % name)
    from bridge import length
    return o, sum(length(p, e) for e in o)
def relaxation(q):
    c = {'slow': 1, 'mean': 2, 'rapid': 3}.get(q.relaxation_class); r = {'IRC:112': {'RM': 7, 'RV': 2 if q.low_relaxation else 1}, 'IRC:18': {'RM': 4, 'RV': 2 if q.low_relaxation else 1}, 'CEB-FIP 2010': {'RM': 9, 'RV': q.relaxation_percent, 'TDMFK': c}, 'CEB-FIP 1990': {'RM': 8, 'RV': q.relaxation_percent}, 'CEB-FIP 1978': {'RM': 1, 'RV': q.relaxation_percent},
         'European': {'RM': 5, 'RV': c}, 'Magura': {'RM': 0, 'RV': 45 if q.low_relaxation else 10, 'bRELAX': True}, 'none': {'RM': 0, 'RV': 0, 'bRELAX': False}}[q.code]
    return dict(r, **({'W_TYPE': 1, 'W_ANGLE': q.unintended_angle} if q.unintended_angle else {}))
def tendons(p, prop, cables, case, split=None):
    p.unit(); m = mat(p, prop.material); A = prop.strands*prop.strand_area/1e6; from bridge import same
    r = {'NAME': prop.name, 'TYPE': 'INTERNAL', 'LT': 'POST', 'MATL': m, 'AREA': round(A, 9), 'D_AREA': prop.duct/1000, 'ASB': prop.slip/1000, 'ASE': prop.slip/1000, 'bBONDED': True, **relaxation(prop), 'US': prop.strength*1000, 'YS': prop.proof*1000, 'FF': prop.friction, 'WF': prop.wobble}; k = same(p, 'TDNT', 'NAME', prop.name, r); p.case(case, 'PS', 'Prestress'); I = []
    for c in cables:
        E, L = chain(p, c.group)
        if isinstance(c, Parabola):
            n = max(8, int(round(L/2))); X = [L*i/n for i in range(n+1)]; a = L*(1-c.flat)/2; g = lambda x, e, mid: e+(mid-e)*(1-(max(0, (a-min(x, L-x))/a))**2); P = [[x, g(x, c.y_end, c.y_middle), g(x, c.end_z, c.middle_z)] for x in sorted(set(X+[a, L-a]))]
        else: P = c.points
        if any(len(x) != 3 for x in P) or any(b[0] <= a[0] for a, b in zip(P, P[1:])): raise MidasError('%s: every point needs x, y, z, with x growing.' % c.name)
        if P[0][0] < -1e-6 or P[-1][0] > L+1e-6: raise MidasError('%s: the tendon goes beyond the girder (0 to %.3f m).' % (c.name, L))
        if any(q.get('NAME') == c.name for q in p.now('TDNA').values()): raise MidasError('Tendon "%s" is in the model already.' % c.name)
        cover(p, E, P, prop, c.name)
        g = p.named('TDGR', 'NAME', c.name.split('-')[0], {})
        i = p.add('TDNA', {'NAME': c.name, 'TDN_GRUP': g, 'TDN_PROP': k, 'ELEM': E, 'BELENG': 0, 'ELENG': 0, 'CURVE': 'SPLINE', 'INPUT': '2D', 'LENG_OPT': 'USER', 'bTP': False, 'DeBondBLEN': 0, 'DeBondELEN': 0, 'SHAPE': 'ELEMENT', 'INS_PT': 'END-I', 'INS_ELEM': E[0], 'AXIS_IJ': 'I-J', 'XAR_ANGLE': 0, 'bPJ': True, 'OFF_YZ': [0, 0],
                           'PROFY': [{'PT': [round(x, 6), round(y, 6)], 'bFIX': False, 'R': 0} for x, y, _ in P], 'PROFZ': [{'PT': [round(x, 6), round(z, 6)], 'bFIX': False, 'R': 0, 'bBOTZ': False} for x, _, z in P]}); lg = p.group('LDGR', c.stage or case); w = c.stress*1000
        p.item('TDPL', i, {'LCNAME': case, 'GROUP_NAME': lg, 'TENDON_NAME': c.name, 'TYPE': 'STRESS', 'ORDER': c.stressed_at.upper(), 'BEGIN': w if c.stressed_at != 'end' else 0, 'END': w if c.stressed_at != 'begin' else 0, 'GROUTING': 1})
        lim = min(.8*prop.strength, .9*prop.proof)
        if c.stress > lim+1e-6: p.warn.append('%s: jacking stress %.0f MPa is above min(0.8 fpk, 0.9 fp0.1k) = %.0f MPa of IRC:112-2020 cl. 7.9.2.' % (c.name, c.stress, lim))
        I.append({'tendon': c.name, 'elements': len(E), 'length_plan_m': round(P[-1][0]-P[0][0], 3), 'lowest_z': round(min(x[2] for x in P), 3), 'jacking_force_kN': round(A*w, 1)})
    p.info['tendons'] = I; p.info['area_each_mm2'] = round(A*1e6, 1); p.notes.append('z is measured from the node line (centre of the section when the section has no offset). Losses are worked out by MIDAS in the construction stage analysis.')
def cover(p, E, P, prop, name):
    """Is every tendon point inside the section?"""
    s = p.now('SECT').get(str(p.now('ELEM')[str(E[0])]['SECT'])) or {}; b = s.get('SECT_BEFORE') or {}; i = b.get('SECT_I') or {}
    if s.get('SECTTYPE') == 'PSC' and i.get('OUTER_POLYGON') and b.get('OFFSET_PT', 'CC') == 'CC': z = [v['Y'] for v in i['OUTER_POLYGON'][0]['VERTEX']]; lo, hi = min(z), max(z)
    elif s.get('SECTTYPE') == 'DBUSER' and i.get('vSIZE') and b.get('OFFSET_PT', 'CC') == 'CC': lo, hi = -i['vSIZE'][0]/2, i['vSIZE'][0]/2
    else: p.warn.append(name+': it was not checked whether the tendon lies inside the concrete (section type or offset).'); return
    d = prop.duct/2000; out = [x for x in P if x[2]-d < lo or x[2]+d > hi]
    if out: raise MidasError('%s: the duct is outside the section at x = %.3f, z = %.3f (section from %.3f to %.3f m).' % (name, out[0][0], out[0][2], lo, hi))

# ------------------------------------------------------------------ time dependent material
class TimeMaterial(Strict):
    material: Annotated[str, Field(description='Name or number of a concrete in the model')]; grade: Annotated[float, Field(ge=15, le=90, description='fck, MPa')]; humidity: Annotated[float, Field(ge=20, le=100, description='Relative humidity, percent')]; notional_size: Annotated[float, Field(gt=0, le=10, description='2 Ac / u in m')]; shrinkage_start: Annotated[float, Field(ge=0, le=100, description='Age in days when drying begins')]; cement: Literal['slow', 'normal', 'rapid']; code: Annotated[Literal['IRC:112', 'IRC:18'], Field(description='Creep and shrinkage')] = 'IRC:112'
def timedep(p, L):
    p.unit(); from bridge import same
    for q in L:
        i = lookup(p, 'MATL', 'NAME', q.material); n = p.now('MATL')[str(i)]['NAME']; a = ('CS '+n)[:20]; b = ('ST '+n)[:20]; irc = q.code == 'IRC:112'
        same(p, 'TDMT', 'NAME', a, {'NAME': a, 'CODE': 'INDIA_IRC_112_2011' if irc else 'INDIA_IRC_18_2000', 'STR': q.grade*1000, 'HU': q.humidity, 'AGE': q.shrinkage_start, 'MSIZE': q.notional_size, 'CTYPE': {'slow': 'SL', 'normal': 'NR', 'rapid': 'RS'}[q.cement]})
        same(p, 'TDME', 'NAME', b, dict({'NAME': b, 'TYPE': 'CODE', 'CODENAME': 'INDIA(IRC:112-2020)' if irc else 'INDIA(IRC:18-2000)', 'STRENGTH': q.grade*1000}, **({'iCTYPE': {'slow': 1, 'normal': 2, 'rapid': 3}[q.cement], 'nAGGRE': 0} if irc else {})))
        old = p.now('TMAT').get(str(i)); r = {'TDMT_NAME': a, 'TDME_NAME': b}
        if old and old != r: p.warn.append('Material %s had another time dependent link (%s); it is replaced.' % (n, old))
        p.change('TMAT', i, r)
    if any(q.code == 'IRC:112' for q in L): p.notes.append('Creep and shrinkage: the API page names only IRC:112-2011. The 2020 edition can be chosen in the window (Properties > Creep/Shrinkage).')

# ------------------------------------------------------------------ construction stages
class Step(Strict): group: str; day: Annotated[Union[Literal['first', 'last'], float], Field(description='Day in the stage')] = 'first'
class Stage(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20)]; days: Zero; elements: Annotated[dict[str, float], Field(description='Structure group: age in days when it becomes active')] = {}; remove_elements: list[str] = []; supports: Annotated[list[str], Field(description='Boundary groups that become active')] = []; remove_supports: list[str] = []; loads: Annotated[list[Union[Step, str]], Field(description='Load groups that become active')] = []; remove_loads: list[str] = []; extra_steps: Annotated[list[float], Field(description='Days inside the stage where results are worked out')] = []
class Composite(Strict): section: Annotated[str, Field(description='Composite section, name or number')]; girder_stage: str; slab_stage: str; slab_material: str; girder_age: Zero; slab_age: Zero; girder_notional_size: Pos; slab_notional_size: Pos
def stages(p, L, final, creep, tendon_loss=True, composite=(), dead_types=()):
    E, B, G = ({r.get('NAME'): r for r in p.now(t).values()} for t in ('GRUP', 'BNGR', 'LDGR')); names = [s.name for s in L]; have = {r.get('NAME') for r in p.have('STAG').values()}
    if len(set(names)) < len(names) or have & set(names): raise MidasError('Stage names are used twice: '+', '.join(sorted(have & set(names) or [n for n in names if names.count(n) > 1])))
    if have: p.warn.append('The model has %d stages already; the new ones come after them.' % len(have))
    act, sup, lod = set(), set(), set()
    for old in p.have('STAG').values(): act |= {a['GRUP_NAME'] for a in old.get('ACT_ELEM') or []}; act -= {a['GRUP_NAME'] for a in old.get('DACT_ELEM') or []}
    for s in L:
        R = {'NAME': s.name, 'DURATION': s.days, 'bSV_RSLT': True, 'bSV_STEP': bool(s.extra_steps), 'bLOAD_STEP': False, 'ADD_STEP': s.extra_steps}; lo = [x if isinstance(x, Step) else Step(group=x) for x in s.loads]
        for what, want, there in (('structure', list(s.elements)+s.remove_elements, E), ('boundary', s.supports+s.remove_supports, B), ('load', [x.group for x in lo]+s.remove_loads, G)):
            b = [x for x in want if x not in there]
            if b: raise MidasError('Stage %s: %s group(s) not in the model: %s. Groups: %s' % (s.name, what, ', '.join(b), ', '.join(map(str, there))))
        for new, old, on, w in ((set(s.elements), set(s.remove_elements), act, 'structure'), (set(s.supports), set(s.remove_supports), sup, 'boundary'), ({x.group for x in lo}, set(s.remove_loads), lod, 'load')):
            if new & on: raise MidasError('Stage %s: %s group active already: %s' % (s.name, w, ', '.join(sorted(new & on))))
            if old-on: raise MidasError('Stage %s: %s group is not active, so it cannot be removed: %s' % (s.name, w, ', '.join(sorted(old-on))))
            on |= new; on -= old
        bad = [d for d in s.extra_steps+[x.day for x in lo if not isinstance(x.day, str)] if not 0 <= d <= s.days]
        if bad: raise MidasError('Stage %s lasts %g days, but a day %g is asked for.' % (s.name, s.days, bad[0]))
        if s.elements: R['ACT_ELEM'] = [{'GRUP_NAME': g, 'AGE': a} for g, a in s.elements.items()]
        if s.remove_elements: R['DACT_ELEM'] = [{'GRUP_NAME': g, 'REDIST': 100} for g in s.remove_elements]
        if s.supports: R['ACT_BNGR'] = [{'BNGR_NAME': g, 'POS': 'DEFORMED'} for g in s.supports]
        if s.remove_supports: R['DACT_BNGR'] = s.remove_supports
        day = lambda d: d.upper() if isinstance(d, str) else 'FIRST' if d == 0 else 'LAST' if d == s.days else '%f' % d
        R['ADD_STEP'] = sorted({*R['ADD_STEP'], *(float(day(x.day)) for x in lo if day(x.day) not in ('FIRST', 'LAST'))})          # MIDAS takes a load day only if it is an additional step of the stage
        if lo: R['ACT_LOAD'] = [{'LOAD_NAME': x.group, 'DAY': day(x.day)} for x in lo]
        if s.remove_loads: R['DACT_LOAD'] = [{'LOAD_NAME': g, 'DAY': 'FIRST'} for g in s.remove_loads]
        p.add('STAG', R)
    import checks; bad, w = checks.stage_supports(p.now)
    if bad: raise MidasError(' | '.join(bad))
    p.warn += w
    cases = [(r.get('NAME'), r.get('TYPE') in ('CS', 'TCS')) for _, r in sorted(p.now('STLD').items(), key=lambda x: int(x[0]))]; cs = [n for n, c in cases if c]
    if lod and not cs: p.warn.append('No load case has the type construction stage load (CS). Stage loads belong in their own cases of that type, last in the list, with their own load groups; the same loads stay as static cases (D, DC, DW, PS) for the combinations.')
    if cs and [c for _, c in cases] != sorted(c for _, c in cases): p.warn.append('Load cases of the type construction stage load are not last in the list: '+', '.join(cs))
    names = [r['NAME'] for r in p.now('STAG').values()]
    if final and final not in names: raise MidasError('final_stage is not one of the stages.')
    all_el = set(p.now('ELEM')); seen = {str(x) for g in act for x in (E[g].get('E_LIST') or [])}
    if all_el-seen: p.warn.append('%d elements are active in no stage at the end.' % len(all_el-seen))
    if G and set(G)-lod: p.notes.append('Load groups that no stage uses (they are applied after the last stage): '+', '.join(sorted(map(str, set(G)-lod))[:12]))
    for x in E.values():
        if x['NAME'] in act and not x.get('E_LIST'): p.warn.append('Group "%s" has no elements.' % x['NAME'])
    C = {'bLAST_FINAL': not final, 'iINC_NLA': 0, 'iNLA_TYPE': 1 if creep else 0, 'bINC_PDL': False, 'bINC_TDE': bool(creep)}
    if final: C['FINAL_STAGE'] = final
    if creep:
        C.update(bCNS=True, TYPE='BOTH', iITER_CR=5, TOL_CR=.01, bOUCC=False, bITS=False, bATS=True, iT10=1, iT100=2, iT1K=5, iT5K=8, iT10K=10, bTTLE_CS=tendon_loss, bRCE=False, bVAR=True, bAPPLY_ELA=False, bTTLE_ES=tendon_loss, iTTLE_ES=0)
        if not p.now('TMAT'): p.warn.append('Creep and shrinkage are on, but no material has time dependent properties (midas_time_dependent).')
    if dead_types: C['vEREC'] = [{'LTYPECC': n, 'EREC': t, 'vLCNAME': cs} for n, t, cs in dead_types]
    (p.change if p.have('STCT') else p.add)(*(('STCT', 1, C) if p.have('STCT') else ('STCT', C, 1)))
    for c in composite:
        if c.girder_stage not in names or c.slab_stage not in names: raise MidasError('Composite section: stage not found.')
        k = lookup(p, 'SECT', 'SECT_NAME', c.section); typ = p.now('SECT')[str(k)].get('SECTTYPE')
        tap = typ == 'TAPERED' and str((p.now('SECT')[str(k)].get('SECT_BEFORE') or {}).get('SHAPE')).startswith('CP')
        if typ != 'COMPOSITE' and not tap: raise MidasError('Section %s is of type %s. Only composite sections can be built in two stages.' % (c.section, typ))
        f = {x: 1 for x in ('AREA', 'ASY', 'ASZ', 'IXX', 'IYY', 'IZZ', 'WAREA', 'IW')}; p.add('CSCS', {'SEC': k, 'ASTAGE': c.girder_stage, 'TYPE': 'NORMAL', 'bTAP': tap, 'vPARTINFO': [dict({'PART': 1, 'MTYPE': 'ELEM', 'MAT': '', 'CSTAGE': '', 'AGE': c.girder_age, 'PARTINFO_H': c.girder_notional_size, 'PARTINFO_VS': 0, 'PARTINFO_M': 0}, **f), dict({'PART': 2, 'MTYPE': 'MATL', 'MAT': str(lookup(p, 'MATL', 'NAME', c.slab_material)), 'CSTAGE': c.slab_stage, 'AGE': c.slab_age, 'PARTINFO_H': c.slab_notional_size, 'PARTINFO_VS': 0, 'PARTINFO_M': 0}, **f)]})
    heavy = {c.slab_material for c in composite if (p.now('MATL')[str(lookup(p, 'MATL', 'NAME', c.slab_material))].get('PARAM') or [{}])[0].get('DEN', 1)}
    if heavy: p.warn.append('The slab part of the composite sections has a material with weight (%s). MIDAS may weigh this part itself from the stage in which it begins; the IRC examples of MIDAS take the load of the wet slab off in that stage. Do that, or use a copy of the material without weight and leave the load on. Then compare the reactions of the two stages.' % ', '.join(sorted(heavy)))
    p.info['stages'] = [{'stage': s.name, 'days': s.days, 'builds': list(s.elements), 'loads': [x if isinstance(x, str) else x.group for x in s.loads]} for s in L]
