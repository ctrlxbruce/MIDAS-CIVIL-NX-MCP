"""Work on any model: copy, extrude, divide, supports and links, loads, earthquake and wind on buildings, storey drift. Records for a plan, units kN, m."""
import copy, math
from collections import Counter
from typing import Annotated, Literal, Optional, Union
import numpy as np
from pydantic import Field, model_validator
import bridge as b, checks, facts, general as g_, loads as L_
from core import Strict
from midas_client import MidasError
from tools_checks import numlist
Pos, Zero, r6 = b.Pos, b.Zero, g_.r6; Nums = Annotated[str, Field(description='Numbers like "1to20 35 40to50by2", or the name of a structure group')]; Vec = Annotated[list[float], Field(min_length=3, max_length=3)]
def numbers(p, s, what='ELEM'):
    """Numbers from text or from a structure group; all must exist"""
    k = next((r for r in p.have('GRUP').values() if r.get('NAME') == s.strip()), None)
    L = [int(x) for x in k.get('E_LIST' if what == 'ELEM' else 'N_LIST') or []] if k else numlist(s) or []; H = p.now(what); miss = [i for i in L if str(i) not in H]
    if miss: raise MidasError('Not in the model: %s %s.' % ('elements' if what == 'ELEM' else 'nodes', checks.some(miss)))
    if not L: raise MidasError('No %s given or found for "%s".' % ('elements' if what == 'ELEM' else 'nodes', s))
    return list(dict.fromkeys(L))
xyz = lambda p, n: np.array([float(p.now('NODE')[str(n)].get(c) or 0) for c in 'XYZ'])
nodes = lambda e: [int(n) for n in e.get('NODE') or [] if n]

# ------------------------------------------------------------------ copy, extrude, divide
class Move(Strict): by: Annotated[Vec, Field(description='Distance of one copy, m')] = [0, 0, 0]; turn: Annotated[float, Field(ge=-360, le=360, description='Degrees about a vertical axis through centre, per copy')] = 0; centre: Annotated[list[float], Field(min_length=2, max_length=2)] = [0, 0]; mirror: Annotated[Optional[Literal['X', 'Y']], Field(description='X: x changes sign about the value of mirror_at')] = None; mirror_at: float = 0
def duplicate(p, E, mv, times, group, supports, loads):
    p.unit(); el = p.have('ELEM'); X = {tuple(np.round(xyz(p, n), 3)+0.0): int(n) for n in p.have('NODE')}; B = b.Build(p); joined = 0
    if mv.mirror and (mv.turn or times != 1): raise MidasError('Mirror makes one copy and goes without turn.')
    if not mv.mirror and not any(mv.by) and not mv.turn: raise MidasError('The copy would lie on the original.')
    if loads and (mv.turn or mv.mirror): raise MidasError('Loads can be copied only by a straight move: a turn would change their direction.')
    if any(p.have(t).get(str(i)) for t in ('FRLS', 'OFFS', 'PRLS', 'ESSF') for i in E): p.warn.append('End releases, offsets and stiffness factors of the originals are not copied.')
    for k in range(1, times+1):
        N = {}; t = math.radians(mv.turn*k); c, s = math.cos(t), math.sin(t); C = np.array([*mv.centre, 0.])
        def new(n):
            nonlocal joined
            if n not in N:
                v = xyz(p, n)
                if mv.mirror: j = 'XY'.index(mv.mirror); v = v.copy(); v[j] = 2*mv.mirror_at-v[j]
                v = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])@(v-C)+C+np.array(mv.by, float)*k; q = tuple(np.round(v, 3)+0.0)
                if q in X: joined += 1
                else: X[q] = B.node(v)
                N[n] = X[q]
            return N[n]
        for i in E:
            r = copy.deepcopy(el[str(i)]); n = nodes(r); m = [new(x) for x in n]; ty = r.get('TYPE'); up = ty in checks.LINE and abs((xyz(p, n[1])-xyz(p, n[0]))[:2]).max() < 1e-6; a = float(r.get('ANGLE') or 0)
            if mv.mirror:
                if ty in checks.PLANE: m = [m[0]]+m[:0:-1]
                elif ty == 'SOLID': h = len(m)//2; m = ([m[0]]+m[h-1:0:-1]+[m[h]]+m[:h:-1]) if len(m) in (6, 8) else [m[0], m[2], m[1]]+m[3:]
                elif up: a = 180-a if mv.mirror == 'X' else -a
                else: a = -a
            elif up: a += mv.turn*k*(1 if xyz(p, n[1])[2] > xyz(p, n[0])[2] else -1)
            if ty in checks.LINE: r['ANGLE'] = r6((a+180) % 360-180)
            r['NODE'] = m+[0]*(len(r.get('NODE') or [])-len(m)); e = B.e; p.add('ELEM', r, e); B.e += 1; B.put(group if times == 1 else '%s %d' % (group, k), m, [e])
            if loads:
                for T in ('BMLD', 'PRES'):
                    for x in (p.have(T).get(str(i)) or {}).get('ITEMS') or []: p.item(T, e, {a: v for a, v in x.items() if a != 'ID'})
        for n, m in N.items():
            for T, on in (('CONS', supports), ('NSPR', supports), ('CNLD', loads)):
                if on and str(m) not in p.have('NODE'):
                    for x in (p.have(T).get(str(n)) or {}).get('ITEMS') or []: p.item(T, m, {a: v for a, v in x.items() if a != 'ID'})
    B.done(); p.info.update(copies=times, elements=len(E)*times, joined_nodes=joined); p.notes.append('Groups, tendons, links and stage data of the originals are not copied. Nodes at the same place are used again.')
def extrude(p, what, nums, by, steps, group, material, section, thickness, angle):
    p.unit(); v = np.array(by, float); B = b.Build(p); X = {tuple(np.round(xyz(p, n), 3)+0.0): int(n) for n in p.have('NODE')}; m = b.mat(p, material) if material is not None else None
    if np.linalg.norm(v) < 1e-6: raise MidasError('by has no length.')
    def at(n, k):
        q = tuple(np.round(xyz(p, n)+v*k, 3)+0.0) if k else None
        if k and q not in X: X[q] = B.node(xyz(p, n)+v*k)
        return X[q] if k else n
    if what == 'nodes_to_beams':
        if m is None or section is None: raise MidasError('nodes_to_beams needs material and section.')
        s = b.sec(p, section)[0]; L = numbers(p, nums, 'NODE')
        for n in L: [B.line(at(n, k), at(n, k+1), m, s, group, angle) for k in range(steps)]
    else:
        E = p.have('ELEM'); L = numbers(p, nums); want = checks.LINE if what == 'lines_to_plates' else checks.PLANE
        if any(E[str(i)].get('TYPE') not in want for i in L): raise MidasError('%s needs %s elements only.' % (what, 'line' if want is checks.LINE else 'plate'))
        if what == 'lines_to_plates':
            if m is None or thickness is None: raise MidasError('lines_to_plates needs material and thickness.')
            t = b.thick(p, thickness)
            for i in L:
                a, c = nodes(E[str(i)])[:2]
                if np.linalg.norm(np.cross(xyz(p, c)-xyz(p, a), v)) < 1e-6: raise MidasError('Element %d lies along the direction of the move.' % i)
                [B.plate([at(a, k), at(c, k), at(c, k+1), at(a, k+1)], m, t, group) for k in range(steps)]
        else:
            if m is None: raise MidasError('plates_to_solids needs material.')
            for i in L:
                n = nodes(E[str(i)]); z = checks.plate_axes([xyz(p, x) for x in n])[2]@v
                if abs(z) < 1e-6: raise MidasError('Plate %d lies in the direction of the move.' % i)
                n = n if z > 0 else [n[0]]+n[:0:-1]                              # normal of the lower face must point into the solid
                for k in range(steps): q = [at(x, k) for x in n]+[at(x, k+1) for x in n]; e = B.e; p.add('ELEM', {'TYPE': 'SOLID', 'MATL': m, 'SECT': 0, 'NODE': q}, e); B.e += 1; B.put(group, q, [e])
    B.done(); p.info['new_elements'] = len(p.new['ELEM']); p.notes.append('The originals stay in the model.'+('' if what == 'nodes_to_beams' else ' If they were only a pattern, delete them afterwards (midas_db_delete), or give them no weight.'))
def divide(p, nums, pieces, cuts=None):
    """Equal pieces, or cuts = {element: [(place 0 to 1, node), ...]}"""
    p.unit(); E = p.have('ELEM'); L = numbers(p, nums); B = b.Build(p); new = {}
    if any(E[str(i)].get('TYPE') not in ('BEAM', 'TRUSS') for i in L): raise MidasError('Only beams can be divided here.')
    if any(E[str(i)].get('TYPE') == 'TRUSS' for i in L): raise MidasError('A truss member that is divided has a joint in the middle and falls over.')
    S = set(L); tied = {int(x) for r in p.have('TDNA').values() for x in r.get('ELEM') or []} & S; taper = {i for i in L if p.have('SECT').get(str(E[str(i)].get('SECT')), {}).get('SECTTYPE') == 'TAPERED'}
    if tied: raise MidasError('Elements %s hold tendons; dividing would break their profiles.' % checks.some(sorted(tied)))
    if taper: raise MidasError('Elements %s have a tapered section; put them in a tapered group first and divide in MIDAS.' % checks.some(sorted(taper)))
    for T in ('FRLS', 'OFFS', 'GTMP', 'BTMP', 'PTNS'):
        bad = [i for i in L if str(i) in p.have(T)]
        if bad: raise MidasError('Elements %s have entries in %s, which cannot be shared among the pieces. Delete them first, divide, then give them again.' % (checks.some(bad), T))
    for i in L:
        r = E[str(i)]; a, c = nodes(r)[:2]; P, Q = xyz(p, a), xyz(p, c); N = [a]+([n for _, n in cuts[i]] if cuts else [B.node(P+(Q-P)*k/pieces) for k in range(1, pieces)])+[c]; F = [0]+([t for t, _ in cuts[i]] if cuts else [k/pieces for k in range(1, pieces)])+[1]; new[i] = [i]; p.change('ELEM', i, dict(r, NODE=[N[0], N[1]]+[0]*(len(r['NODE'])-2)))
        for u, v in zip(N[1:], N[2:]): e = B.e; p.add('ELEM', dict(copy.deepcopy(r), NODE=[u, v]+[0]*(len(r['NODE'])-2)), e); B.e += 1; new[i].append(e)
        old = (p.have('BMLD').get(str(i)) or {}).get('ITEMS') or []
        if old:
            out = [[] for _ in F[1:]]
            for x in old:
                D, W = [float(v) for v in x.get('D') or [0]*4], [float(v) for v in x.get('P') or [0]*4]; q = {a: v for a, v in x.items() if a not in ('ID', 'D', 'P')}
                for k in range(len(F)-1):
                    u, v = F[k], F[k+1]
                    if x['TYPE'].startswith('UNI'):
                        pts = [(D[0], W[0])]
                        for d, w in zip(D[1:], W[1:]):
                            if d > pts[-1][0]+1e-9: pts.append((d, w))
                        lo, hi = max(u, pts[0][0]), min(v, pts[-1][0])
                        if hi-lo < 1e-9: continue
                        s = [lo]+[d for d, _ in pts if lo+1e-9 < d < hi-1e-9]+[hi]; f = [float(np.interp(d, *zip(*pts))) for d in s]; out[k].append(dict(q, D=([r6((d-u)/(v-u)) for d in s]+[0]*4)[:4], P=([r6(w) for w in f]+[0]*4)[:4]))
                    elif x['TYPE'].startswith('CON'):
                        s = [(d, w) for d, w in zip(D, W) if w and (u <= d < v or k == len(F)-2 and abs(d-1) < 1e-9)]
                        if s: out[k].append(dict(q, D=([r6((d-u)/(v-u)) for d, _ in s]+[0]*4)[:4], P=([w for _, w in s]+[0]*4)[:4]))
                    else: raise MidasError('Element %d: load type %s cannot be divided.' % (i, x['TYPE']))
            for e, O in zip(new[i], out):
                if O or e == i: p.change('BMLD', e, {'ITEMS': [dict(x, ID=k+1) for k, x in enumerate(O)]})
        if str(i) in p.have('EDMP'): [p.add('EDMP', copy.deepcopy(p.have('EDMP')[str(i)]), e) for e in new[i][1:]]
        for T in ('ESSF', 'ETMP', 'TMLD', 'CRPC'):
            for x in (p.have(T).get(str(i)) or {}).get('ITEMS') or []: [p.item(T, e, {a: v for a, v in x.items() if a != 'ID'}) for e in new[i][1:]]
    for k, r in p.have('GRUP').items():
        hit = [i for i in r.get('E_LIST') or [] if int(i) in S]
        if hit: p.change('GRUP', k, dict(r, E_LIST=sorted(set(map(int, r['E_LIST'])) | {e for i in hit for e in new[int(i)]}), N_LIST=sorted(set(map(int, r.get('N_LIST') or [])) | {n for i in hit for e in new[int(i)] for n in p.now('ELEM')[str(e)]['NODE'] if n})))
    if any(p.have(T) for T in ('LLANID', 'SLAN')) : p.warn.append('The model has traffic lanes: lanes name single elements, so make them again after dividing.')
    p.info.update(divided=len(L), new_elements=sum(len(v)-1 for v in new.values())); p.notes.append('The first piece keeps the old number. Beam loads, temperature, stiffness factors and groups were shared among the pieces.')

# ------------------------------------------------------------------ supports, springs, links, releases
class Hold(Strict): nodes: Nums; type: Annotated[str, Field(description='fixed, pinned, or 6 to 7 digits X Y Z RX RY RZ (warping), 1 = held')]
class Spring(Strict): nodes: Nums; k: Annotated[list[Zero], Field(min_length=6, max_length=6, description='kN/m in X, Y, Z and kNm/rad about X, Y, Z')]
class Soil(Strict): elements: Annotated[Nums, Field(description='Plates, or beams with width')]; modulus: Annotated[float, Field(gt=0, description='Subgrade modulus, kN/m3, from the soil report')]; width: Annotated[Optional[float], Field(gt=0, description='Beams: contact width, m')] = None; sideways: Annotated[float, Field(ge=0, le=1, description='Horizontal spring as share of the vertical one')] = .5
class Link(Strict):
    first: int; second: int; kind: Annotated[Literal['general', 'rigid', 'tension_only', 'compression_only', 'force_deformation'], Field(description='The last three need a nonlinear analysis')]; function: Annotated[Optional[str], Field(description='force_deformation: name of a function from midas_force_deformation_function')] = None; direction: Annotated[Optional[Literal['x', 'y', 'z', 'about_x', 'about_y', 'about_z']], Field(description='force_deformation: axis of the link')] = None; k: Annotated[Optional[list[Zero]], Field(min_length=1, max_length=6, description='general: 6 values along x, y, z and about x, y, z of the link; the others: 1 value along it, kN/m')] = None; angle: float = 0
    @model_validator(mode='after')
    def ok(self):
        f = self.kind == 'force_deformation'
        if f != (self.function is not None) or f != (self.direction is not None) or f and self.k: raise ValueError('force_deformation needs function and direction and no k; the others go without them')
        if (self.kind in ('rigid', 'force_deformation')) != (self.k is None) or self.k and len(self.k) != (6 if self.kind == 'general' else 1): raise ValueError('general needs 6 stiffnesses, tension_only and compression_only 1, rigid none')
        return self
class Rigid(Strict): master: int; slaves: Nums; dof: Annotated[str, Field(pattern=r'^[01]{6}$', description='111111 = fully rigid; 110001 = floor stiff in plan')] = '111111'
class Release(Strict): elements: Nums; end: Literal['i', 'j', 'both']; free: Annotated[list[Literal['Fx', 'Fy', 'Fz', 'Mx', 'My', 'Mz']], Field(min_length=1, description='Released in local axes; a hinge is ["My", "Mz"]')]
def boundaries(p, group, holds, springs, soil, links, rigids, releases):
    p.unit(); p.group('BNGR', group); c = Counter(); N = p.have('NODE')
    if not any((holds, springs, soil, links, rigids, releases)): raise MidasError('Nothing was given.')
    for h in holds:
        for n in numbers(p, h.nodes, 'NODE'):
            if str(n) in p.now('CONS'): raise MidasError('Node %d is supported already.' % n)
            b.support(p, n, g_.dof(h.type), group); c['supports'] += 1
    for s in springs:
        if not any(s.k): raise MidasError('A spring needs a stiffness.')
        for n in numbers(p, s.nodes, 'NODE'): p.item('NSPR', n, {'TYPE': 'LINEAR', 'F_S': [False]*6, 'SDR': [r6(k) for k in s.k], 'GROUP_NAME': group}); c['springs'] += 1
    for s in soil:
        E = numbers(p, s.elements); T = {p.have('ELEM')[str(e)].get('TYPE') in checks.LINE for e in E}
        if len(T) > 1 or T == {True} and s.width is None or T == {False} and (s.width or any(p.have('ELEM')[str(e)].get('TYPE') not in checks.PLANE for e in E)): raise MidasError('soil: give either plates without width or beams with width.')
        if T == {True}:
            S = {}
            for e in E:
                for n in nodes(p.have('ELEM')[str(e)])[:2]: S[n] = S.get(n, 0)+b.length(p, e)*s.width/2
        else: S = g_.corners(p, E)
        g_.ground(p, S, s.modulus, s.sideways, group); c['soil springs'] += len(S); p.info['soil_area_m2'] = r6(p.info.get('soil_area_m2', 0)+sum(S.values()))
    for l in links:
        for n in (l.first, l.second):
            if str(n) not in N: raise MidasError('Node %d is not in the model.' % n)
        r = {'NODE': [l.first, l.second], 'LINK': {'general': 'GEN', 'rigid': 'RIGID', 'tension_only': 'TENS', 'compression_only': 'COMP', 'force_deformation': 'MULTI LINEAR'}[l.kind], 'ANGLE': l.angle, 'BNGR_NAME': group}
        if l.k: r.update(SDR=[r6(k) for k in l.k]+[0]*(6-len(l.k)), bSHEAR=False, DR=[.5, .5])
        if l.kind == 'general': r['R_S'] = [False]*6
        if l.function:
            j = b.lookup(p, 'MLFC', 'NAME', l.function); turn = l.direction.startswith('about')
            if (p.have('MLFC')[str(j)].get('TYPE') == 'MOMENT') != turn: raise MidasError('Function %s does not fit the direction %s: force goes with x, y, z and moment with about_x, about_y, about_z.' % (l.function, l.direction))
            r.update(DIR=['x', 'y', 'z', 'about_x', 'about_y', 'about_z'].index(l.direction), MLFC=j, DRENDI=.5 if l.direction in ('y', 'z') else 0)
        p.add('ELNK', r); c['links'] += 1
    if any(l.kind.endswith('only') or l.function for l in links): p.warn.append('Links for tension or compression only, or with a force-deformation function: MIDAS solves them by iteration; results of single cases must not be added.')
    for q in rigids:
        S = [n for n in numbers(p, q.slaves, 'NODE') if n != q.master]
        if str(q.master) not in N or not S: raise MidasError('Rigid link: the master %d or the slaves are missing.' % q.master)
        twice = {int(x) for _, r in ((k, r) for k, v in p.now('RIGD').items() for r in v.get('ITEMS') or []) for x in r.get('S_NODE') or []} & set(S)
        if twice: raise MidasError('Nodes %s are slaves of another rigid link already.' % checks.some(sorted(twice)))
        p.item('RIGD', q.master, {'GROUP_NAME': group, 'DOF': int(q.dof), 'S_NODE': S}); c['rigid links'] += 1
    for q in releases:
        f = ''.join('1' if k in q.free else '0' for k in ('Fx', 'Fy', 'Fz', 'Mx', 'My', 'Mz'))+'0'
        for e in numbers(p, q.elements):
            if p.have('ELEM')[str(e)].get('TYPE') != 'BEAM': raise MidasError('Element %d is no beam.' % e)
            if str(e) in p.now('FRLS'): raise MidasError('Element %d has a release already.' % e)
            p.item('FRLS', e, {'GROUP_NAME': group, 'bVALUE': False, 'FLAG_I': f if q.end != 'j' else '0000000', 'VALUE_I': [0]*7, 'FLAG_J': f if q.end != 'i' else '0000000', 'VALUE_J': [0]*7}); c['releases'] += 1
        if q.end == 'both' and 'Mx' in q.free: p.warn.append('A beam released about its own axis at both ends spins freely.')
    p.info['made'] = dict(c)

# ------------------------------------------------------------------ loads on anything
AX = Literal['GX', 'GY', 'GZ', 'LX', 'LY', 'LZ']
class AtNodes(Strict): kind: Literal['nodes']; nodes: Nums; force: Annotated[Vec, Field(description='kN in global X, Y, Z; down is negative Z')] = [0, 0, 0]; moment: Annotated[Vec, Field(description='kNm about global X, Y, Z')] = [0, 0, 0]
class OnLine(Strict):
    kind: Literal['line']; elements: Annotated[Nums, Field(description='Beams. With places: a structure group or numbers in one line')]; direction: AX = 'GZ'; value: Annotated[Optional[float], Field(description='The same on all, kN/m')] = None; moment: Annotated[bool, Field(description='true: kNm/m, or kNm for points')] = False
    places: Annotated[Optional[list[list[float]]], Field(min_length=2, max_length=50, description='[distance along the whole line in m, kN/m]: straight between the places')] = None; points: Annotated[Optional[list[list[float]]], Field(min_length=1, max_length=100, description='[distance along the whole line in m, kN]')] = None
    @model_validator(mode='after')
    def ok(self):
        if sum(v is not None for v in (self.value, self.places, self.points)) != 1: raise ValueError('give one of value, places, points')
        if any(len(x) != 2 for x in (self.places or [])+(self.points or [])): raise ValueError('every place needs two numbers')
        return self
class OnPlates(Strict): kind: Literal['pressure']; elements: Nums; direction: Annotated[Union[AX, Vec], Field(description='Axis or own vector; LZ is the normal of the plate')] = 'GZ'; value: Annotated[float, Field(description='kN/m2')]; on_plan: Annotated[bool, Field(description='Per m2 of the projected area (snow, live load on slopes)')] = False
class Fluid(Strict): kind: Literal['fluid']; elements: Annotated[Nums, Field(description='Plates')]; surface: Annotated[float, Field(description='Global Z where the pressure is zero, m')]; weight: Annotated[float, Field(gt=0, description='kN/m3: water 9.81; earth: weight x coefficient')]; extra: Annotated[float, Field(ge=0, description='Even pressure on top, kN/m2')] = 0; away_from: Annotated[Vec, Field(description='A point inside the liquid or earth; the pressure pushes the plates away from it')]
class Floor(Strict): kind: Literal['floor']; name: Annotated[str, Field(min_length=1, max_length=20)]; corners: Annotated[list[int], Field(min_length=3, max_length=60, description='Nodes around the area; beams must stand on all edges')]; value: Annotated[float, Field(description='kN/m2, down is negative')]; span: Annotated[Literal['one_way', 'two_way', 'by_centroid', 'by_length'], Field(description='one_way: carries in the direction from corner 1 to 2')] = 'two_way'
class Patch(Strict): kind: Literal['patch']; name: Annotated[str, Field(min_length=1, max_length=20)]; centre: Annotated[Vec, Field(description='On the plates, m')]; length: Pos; width: Pos; along: Annotated[Vec, Field(description='Direction of the length')] = [1, 0, 0]; normal: Annotated[Vec, Field(description='Of the plates')] = [0, 0, 1]; force: Annotated[float, Field(description='Whole load, kN; + along normal')]
class Shift(Strict): kind: Literal['displacement']; nodes: Nums; move: Annotated[list[Optional[float]], Field(min_length=6, max_length=6, description='m and rad in X, Y, Z, about X, Y, Z; null = not given')]
class Pull(Strict): kind: Literal['pretension']; elements: Annotated[Nums, Field(description='Trusses, cables or beams')]; force: Annotated[float, Field(description='kN, + tension')]
class Weight(Strict): kind: Literal['self_weight']; factor: Vec = [0, 0, -1]
AnyLoad = Annotated[Union[AtNodes, OnLine, OnPlates, Fluid, Floor, Patch, Shift, Pull, Weight], Field(discriminator='kind')]
def oneline(p, E):
    """Elements of a line in order, with their length and whether they run forward"""
    el = p.have('ELEM'); A = {e: nodes(el[str(e)])[:2] for e in E}; c = Counter(n for v in A.values() for n in v); ends = [n for n, k in c.items() if k == 1]
    if len(ends) != 2 or max(c.values()) > 2: raise MidasError('These elements are not one line without branches.')
    n = next((v[0] for v in A.values() if v[0] in ends), ends[0]); o = []; left = dict(A)
    while left:
        e = next((e for e, v in left.items() if n in v), None)
        if e is None: raise MidasError('These elements are not one line.')
        v = left.pop(e); o.append((e, b.length(p, e), v[0] == n)); n = v[1] if v[0] == n else v[0]
    return o
def general_loads(p, case, typ, group, L, before):
    p.unit(); p.case(case, typ); g = p.group('LDGR', group or case); el = p.have('ELEM'); T = np.zeros(3); known = True; R3 = np.eye(3)
    for q in L:
        if q.kind == 'nodes':
            if not any(q.force+q.moment): raise MidasError('A nodal load without value.')
            N = numbers(p, q.nodes, 'NODE'); T += np.array(q.force)*len(N)
            for n in N: p.item('CNLD', n, {'LCNAME': case, 'GROUP_NAME': g, **{k: r6(v) for k, v in zip(('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ'), q.force+q.moment)}})
        elif q.kind == 'line':
            E = numbers(p, q.elements); known &= q.direction[0] == 'G'
            if any(el[str(e)].get('TYPE') not in checks.LINE for e in E): raise MidasError('Line loads need line elements.')
            t = 'MOMENT' if q.moment else 'LOAD'; F = 0
            if q.value is not None: [b.line_load(p, e, case, q.value, q.direction, 'UNI'+t, group=g) for e in E]; F = q.value*sum(b.length(p, e) for e in E)
            else:
                O = oneline(p, E); s = 0; total = sum(l for _, l, _ in O); Q = sorted(q.places or q.points); far = [d for d, _ in Q if not -1e-6 <= d <= total+1e-6]
                if far: raise MidasError('Place %g m is not on the line of %.3f m.' % (far[0], total))
                for e, l, fwd in O:
                    if q.places:
                        lo, hi = max(s, Q[0][0]), min(s+l, Q[-1][0])
                        if hi-lo > 1e-6:
                            x = [lo]+[d for d, _ in Q if lo+1e-6 < d < hi-1e-6]+[hi]; w = [float(np.interp(d, *zip(*Q))) for d in x]; F += sum((a+c)/2*(v-u) for a, c, u, v in zip(w, w[1:], x, x[1:])); d = [(v-s)/l for v in x]
                            if not fwd: d, w = [1-v for v in d[::-1]], w[::-1]
                            for i in range(0, len(x)-1, 3): b.line_load(p, e, case, 0, q.direction, 'UNI'+t, D=([r6(v) for v in d[i:i+4]]+[0]*4)[:4], P=([r6(v) for v in w[i:i+4]]+[0]*4)[:4], group=g)
                    else:
                        x = [((d-s)/l, w) for d, w in Q if s-1e-9 <= d < s+l-1e-9 or e == O[-1][0] and abs(d-total) < 1e-6]; F += sum(w for _, w in x); x = [(min(max(d if fwd else 1-d, 0), 1), w) for d, w in x]
                        for i in range(0, len(x), 4): b.line_load(p, e, case, 0, q.direction, 'CON'+t, D=([r6(d) for d, _ in x[i:i+4]]+[0]*4)[:4], P=([r6(w) for _, w in x[i:i+4]]+[0]*4)[:4], group=g)
                    s += l
            if q.direction[0] == 'G' and not q.moment: T += F*R3[checks.AX[q.direction]]
        elif q.kind in ('pressure', 'fluid'):
            E = numbers(p, q.elements)
            if any(el[str(e)].get('TYPE') not in checks.PLANE for e in E): raise MidasError('Pressure needs plate elements.')
            for e in E:
                P = [xyz(p, n) for n in nodes(el[str(e)])]; z = checks.plate_axes(P); A = checks.area(P)
                if q.kind == 'pressure':
                    own = isinstance(q.direction, list); v = np.array(q.direction, float)/np.linalg.norm(q.direction) if own and any(q.direction) else None if own else R3[checks.AX[q.direction]] if q.direction in checks.AX else z[checks.LX[q.direction]]
                    if v is None: raise MidasError('direction has no length.')
                    if q.on_plan and (own or q.direction[0] != 'G'): raise MidasError('on_plan works with GX, GY, GZ.')
                    r = {'CMD': 'PRES', 'ELEM_TYPE': 'PLATE', 'FACE_EDGE_TYPE': 'FACE', 'OPT_PROJECTION': q.on_plan, 'LCNAME': case, 'GROUP_NAME': g, 'DIRECTION': 'VECTOR' if own else q.direction, 'FORCES': [r6(q.value), 0, 0, 0, 0]}
                    if own: r['VECTORS'] = [r6(x) for x in v]
                    p.item('PRES', e, r); T += q.value*A*v*(abs(z[2]@v) if q.on_plan else 1)
                else:
                    f = [q.weight*(q.surface-x[2])+q.extra if x[2] <= q.surface+1e-9 else 0 for x in P]
                    if not any(f): continue
                    if min(x[2] for x in P) < q.surface-1e-6 < q.surface+1e-6 < max(x[2] for x in P): p.warn.append('The surface lies inside a row of plates: the pressure there is not exact.')
                    s = z[2]@(sum(P)/len(P)-np.array(q.away_from, float))
                    if abs(s) < 1e-6: raise MidasError('away_from lies in the plane of plate %d.' % e)
                    v = z[2]*(1 if s > 0 else -1); g_.press(p, e, case, v, f, g); m = checks.Model(None, {'NODE': p.have('NODE'), 'ELEM': {str(e): el[str(e)]}, 'PRES': {str(e): {'ITEMS': [p.new['PRES'][str(e)]['ITEMS'][-1]]}}, **{t: {} for t in ('CNLD', 'BMLD', 'BODF', 'ETMP', 'STMP', 'GTMP', 'BTMP', 'NTMP', 'TDPL', 'SDSP')}}); T += checks.loads(m)[case]['F']
        elif q.kind == 'floor':
            for n in q.corners:
                if str(n) not in p.have('NODE'): raise MidasError('Node %d is not in the model.' % n)
            P = [xyz(p, n) for n in q.corners]; A = np.linalg.norm(sum(np.cross(u-P[0], v-P[0]) for u, v in zip(P[1:], P[2:])))/2; N = {n for r in el.values() if r.get('TYPE') in checks.LINE for n in nodes(r)}; bare = [n for n in q.corners if n not in N]
            if bare: raise MidasError('Nodes %s of the floor have no beam: MIDAS gives floor loads to beams only. For plates use pressure.' % checks.some(bare))
            old = next((r for r in p.now('FBLD').values() if r.get('NAME') == q.name), None); I = [{'LCNAME': case, 'FLOOR_LOAD': q.value, 'OPT_SUB_BEAM_WEIGHT': False}]
            if old and old.get('ITEM') != I: raise MidasError('Floor load "%s" is in the model with other values. Take another name.' % q.name)
            if not old: p.add('FBLD', {'NAME': q.name, 'DESC': '', 'ITEM': I})
            t = ['one_way', 'two_way', 'by_centroid', 'by_length'].index(q.span)+1; r = {'FLOOR_LOAD_TYPE_NAME': q.name, 'FLOOR_DIST_TYPE': t, 'DIR': 'GZ', 'OPT_PROJECTION': False, 'DESC': '', 'GROUP_NAME': g, 'NODES': q.corners}
            if t < 3: r.update(SUB_BEAM_NUM=0, SUB_BEAM_ANGLE=0, UNIT_SELF_WEIGHT=0, OPT_EXCLUDE_INNER_ELEM_AREA=False)
            if t == 1: r['LOAD_ANGLE'] = 0
            if t == 2: r['OPT_ALLOW_POLYGON_TYPE_UNIT_AREA'] = False
            p.add('FBLA', r); T[2] += q.value*A; p.notes.append('Floor loads: MIDAS itself shares them among the beams. After the analysis compare the reactions with the total here (midas_load_validation does not count them).')
        elif q.kind == 'patch':
            x = np.array(q.along, float); z = np.array(q.normal, float)
            if not np.linalg.norm(z) or not np.linalg.norm(np.cross(z, x)): raise MidasError('Patch: along and normal are not usable.')
            z /= np.linalg.norm(z); x -= x@z*z; x /= np.linalg.norm(x); y = np.cross(z, x); w = q.force/q.length/q.width; O = np.array(q.centre, float)
            on = [e for e, r in el.items() if r.get('TYPE') in checks.PLANE and all(abs((xyz(p, n)-O)@z) < .001 for n in nodes(r))]
            if not on: raise MidasError('No plates in the plane of the patch.')
            i = p.add('PNLD', {'NAME': q.name, 'DESC': '', 'LTYPE': 'AREA', 'COPY_X': [], 'COPY_Y': [], 'SEQ': p.next('PNLD'), 'AREALOAD': {'bUNIFORM': False, 'b3PNT': False, 'X': [-q.length/2, q.length/2, q.length/2, -q.length/2], 'Y': [-q.width/2, -q.width/2, q.width/2, q.width/2], 'LOAD': [r6(w)]*4}})
            p.add('PNLA', {'LCNAME': case, 'LOAD_GROUP': g, 'PNLD_KEY': i, 'ELEM_TYPE': 'PLATE', 'POINT_ORIGIN': [r6(v) for v in O], 'AXIS_X': [r6(v) for v in O+x], 'AXIS_Y': [r6(v) for v in O+y], 'TOL': .001, 'SELECT_TYPE': 'ON_PLANE', 'LOAD_DIR': 'NORMAL_PLANE', 'PROJECT_TYPE': 'NO', 'DESC': ''}); T += q.force*z
            p.warn.append('Patch load: AXIS_X and AXIS_Y are written as points on the axes. This was not proven on a real model: look at the load in MIDAS and compare the reactions with the total here.')
        elif q.kind == 'displacement':
            if all(v is None for v in q.move): raise MidasError('A displacement without value.')
            for n in numbers(p, q.nodes, 'NODE'): p.item('SDSP', n, {'LCNAME': case, 'GROUP_NAME': g, 'VALUES': [{'OPT_FLAG': v is not None, 'DISPLACEMENT': v or 0} for v in q.move]})
            p.notes.append('MIDAS holds a node in every direction in which a displacement is given, in this load case.')
        elif q.kind == 'pretension':
            for e in numbers(p, q.elements):
                if el[str(e)].get('TYPE') not in checks.LINE: raise MidasError('Pretension needs line elements.')
                p.item('PTNS', e, {'LCNAME': case, 'GROUP_NAME': g, 'TENSION': q.force})
        else:
            if any(r.get('LCNAME') == case for r in p.now('BODF').values()): raise MidasError('This case has self weight already.')
            if q.factor[2] and p.have('BODF'): p.warn.append('The model has self weight in another case too: do not add both.')
            p.add('BODF', {'LCNAME': case, 'GROUP_NAME': g, 'FV': q.factor}); known = False
    if before:
        r = next(iter(p.have('PLCB').items()), None); have = list((r[1] if r else {}).get('LCNAME_ITEM') or [])
        if case not in have:
            if r: p.change('PLCB', r[0], {'LCNAME_ITEM': have+[case]})
            else: p.add('PLCB', {'LCNAME_ITEM': [case]}, 1)
    p.info['total_kN'] = {k: round(float(v), 4) for k, v in zip('XYZ', T)}; p.info['case'] = case
    if not known: p.notes.append('Self weight and loads in local directions are not in this total.')

# ------------------------------------------------------------------ earthquake, wind and drift of buildings
def levels(M, given=None, base=None):
    """[(level, nodes, master)] above the base. Without given levels: heights of floors that are rigid in plan"""
    RIG = {round(M.X[k][2], 3): k for k, r in M.items('RIGD') if str(r.get('DOF')).rjust(6, '0') == '110001' and k in M.X}; Z = sorted(round(z, 3) for z in given) if given else sorted(RIG)
    if not Z: raise MidasError('No floors found. Give levels (global Z of every floor, m).')
    z0 = base if base is not None else min(x[2] for x in M.X.values()); o = []
    if Z[0] <= z0+1e-6: raise MidasError('The lowest level must be above the base at %g m.' % z0)
    for z in Z:
        n = [k for k, x in M.X.items() if abs(x[2]-z) < .005 and k != RIG.get(z)]
        if not n: raise MidasError('No nodes at level %g m.' % z)
        o.append((z, n, RIG.get(z)))
    return z0, o
SYSTEM = {'rc_frame': .075, 'composite_frame': .080, 'steel_frame': .085}
class Quake(Strict):
    zone: Literal['II', 'III', 'IV', 'V']; importance: Annotated[float, Field(ge=1, le=2)]; R: Annotated[float, Field(ge=1, le=6, description='Response reduction factor')]; soil: Annotated[Literal['I', 'II', 'III'], Field(description='I rock or hard, II medium, III soft')]; system: Annotated[Literal['rc_frame', 'composite_frame', 'steel_frame', 'infilled_or_walls', 'own_period'], Field(description='Formula of the period')]
    periods: Annotated[Optional[list[Pos]], Field(min_length=2, max_length=2, description='own_period: seconds in X and Y')] = None; mass_cases: Annotated[dict[str, Annotated[float, Field(gt=0, le=2)]], Field(min_length=1, description='{"B1 Self weight": 1, "Live": 0.25}: dead loads 1, live load 0.25 up to 3 kN/m2, 0.5 above, none on the roof')]
    levels: Annotated[Optional[list[float]], Field(description='Global Z of the floors, m. Empty = floors rigid in plan')] = None; base: Annotated[Optional[float], Field(description='Global Z of the base; empty = lowest node')] = None; torsion: Annotated[bool, Field(description='Two cases per direction with 5 % accidental eccentricity; needs floors rigid in plan')]
def put(p, M, case, d, F, z, N, master, W, group, turn=0):
    if master: p.item('CNLD', master, {'LCNAME': case, 'GROUP_NAME': group, **{k: 0 for k in ('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ')}, 'F'+d: r6(F), 'MZ': r6(turn)}); return
    w = {n: W.get(n, 0) for n in N}; s = sum(w.values()); w = w if s > 0 else {n: 1 for n in N}; s = sum(w.values())
    for n, v in w.items():
        if v: p.item('CNLD', n, {'LCNAME': case, 'GROUP_NAME': group, **{k: 0 for k in ('FX', 'FY', 'FZ', 'MX', 'MY', 'MZ')}, 'F'+d: r6(F*v/s)})
def quake(p, q):
    p.unit(); M = checks.Model(p.m); z0, Lv = levels(M, q.levels, q.base); names = {r.get('NAME') for r in M['STLD'].values()}; bad = sorted(set(q.mass_cases)-names)
    if bad: raise MidasError('Load case %s is not in the model.' % ', '.join(bad))
    if (q.system == 'own_period') != (q.periods is not None): raise MidasError('periods belong to own_period.')
    miss = {k for c, r in checks.loads(M, set(q.mass_cases)).items() for k in r['left_out']}
    if miss: raise MidasError('Not counted in the weight: %s.' % ', '.join(sorted(miss)))
    if any(i.get('LCNAME') in q.mass_cases for r in p.have('FBLD').values() for i in r.get('ITEM') or []): raise MidasError('A mass case holds floor loads (FBLA), which MIDAS shares itself; their weight on each floor is not known here.')
    W = L_.masses(M, q.mass_cases); Z = np.array([z for z, _, _ in Lv]); w = np.zeros(len(Z)); low = 0
    for n, v in W.items():
        h = M.X[n][2]; j = int(np.argmin(abs(np.r_[z0, Z]-h)))
        if j: w[j-1] += v
        else: low += v
    if min(w) <= 0: raise MidasError('Floor at %g m has no weight.' % Z[int(np.argmin(w))])
    h = Z-z0; H = h[-1]; X = np.array([M.X[n] for _, N, _ in Lv for n in N]); dim = np.ptp(X, 0)[:2]; c, k = L_.SOIL[{'I': 'rock', 'II': 'medium', 'III': 'soft'}[q.soil]]; z = {'II': .1, 'III': .16, 'IV': .24, 'V': .36}[q.zone]; least = {'II': .007, 'III': .011, 'IV': .016, 'V': .024}[q.zone]; O = {}
    for i, d in enumerate('XY'):
        T = q.periods[i] if q.periods else SYSTEM[q.system]*H**.75 if q.system in SYSTEM else .09*H/math.sqrt(dim[i]); Sa = 2.5 if T <= c else k/min(T, 4); Ah = z/2*q.importance/q.R*Sa; a = max(Ah, least); V = a*w.sum(); F = V*w*h**2/(w*h**2).sum(); e = .05*dim[1-i]
        for s, t in ((1, '+'), (-1, '-')) if q.torsion else ((0, ''),):
            C = 'EQ %s%s' % (d, t); p.case(C, 'E', 'IS 1893 static, zone %s' % q.zone); g = p.group('LDGR', C)
            if any(x.get('LCNAME') == C for r in p.have('CNLD').values() for x in r.get('ITEMS') or []): raise MidasError('Case %s has loads already. Take them out with midas_remove_loads.' % C)
            for f, (zz, N, m) in zip(F, Lv):
                if q.torsion and not m: raise MidasError('torsion needs floors that are rigid in plan; none at %g m.' % zz)
                put(p, M, C, d, f, zz, N, m, W, g, s*e*f)
        O[d] = {'period_s': round(T, 4), 'Sa_g': round(Sa, 4), 'Ah': round(Ah, 5), 'least_Ah_table_7': least, 'base_shear_kN': round(V, 3), 'eccentricity_m': round(e, 3) if q.torsion else 0, 'floor_forces_kN': [round(f, 3) for f in F]}
    p.info['earthquake'] = {'seismic_weight_kN': round(w.sum(), 3), 'weight_at_base_not_counted_kN': round(low, 3), 'floors': [{'level_m': float(a), 'weight_kN': round(b_, 3)} for a, b_ in zip(Z, w)], **O}
    if H >= 15 or q.zone != 'II': p.warn.append('IS 1893:2016 cl. 7.7.1 allows the static method alone only for regular buildings below 15 m in zone II. Run also a response spectrum (midas_response_spectrum) and scale it to this base shear.')
    if q.torsion: p.notes.append('Forces act at the master node of each floor. The 5 % eccentricity is there; the factor 1.5 on the calculated eccentricity of IS 1893 cl. 7.8 is not.')
    p.notes += ['Formulas after IS 1893 (Part 1):2016 cl. 6.4 and 7. The IS books are not in the library of this server: check the values against your copy.', 'Weight between two floors goes to the nearer one. Combine with 100 % + 30 % where the code wants it.']
K2 = {1: (1.05, 1.09, 1.12, 1.15, 1.20, 1.26), 2: (1.00, 1.05, 1.07, 1.12, 1.17, 1.24), 3: (.91, .97, 1.01, 1.06, 1.12, 1.20), 4: (.80, .80, .80, .97, 1.10, 1.20)}
class Wind(Strict):
    basic_speed: Annotated[float, Field(ge=20, le=70, description='Vb, m/s, from the map')]; terrain: Annotated[int, Field(ge=1, le=4, description='Category')]; k1: Annotated[float, Field(ge=.5, le=1.3, description='Risk factor')]; k3: Annotated[float, Field(ge=1, le=1.5, description='Topography')] = 1; k4: Annotated[float, Field(ge=1, le=1.3, description='Importance in cyclone areas')] = 1; Kd: Annotated[float, Field(ge=.8, le=1, description='Wind direction factor')] = .9; Kc: Annotated[float, Field(ge=.8, le=1, description='Combination factor')] = 1
    force_x: Annotated[float, Field(gt=0, le=3, description='Force coefficient Cf for wind along X, from IS 875 Part 3')]; force_y: Annotated[float, Field(gt=0, le=3)]; levels: Optional[list[float]] = None; base: Annotated[Optional[float], Field(description='Global Z of the ground')] = None; width_x: Annotated[Optional[float], Field(gt=0, description='Size of the building along X; empty = from the nodes')] = None; width_y: Optional[Pos] = None
def windload(p, q):
    p.unit(); M = checks.Model(p.m); z0, Lv = levels(M, q.levels, q.base); X = np.array([M.X[n] for _, N, _ in Lv for n in N]); dim = np.ptp(X, 0)[:2]; size = [q.width_x or float(dim[0]), q.width_y or float(dim[1])]; Z = [z for z, _, _ in Lv]; H = Z[-1]-z0; O = {}
    if H > 100: raise MidasError('More than 100 m: a gust analysis is needed.')
    for i, d in enumerate('XY'):
        C = 'Wind '+d; wide = size[1-i]; cf = (q.force_x, q.force_y)[i]; p.case(C, 'W', 'IS 875 Part 3'); g = p.group('LDGR', C); R = []
        if any(x.get('LCNAME') == C for r in p.have('CNLD').values() for x in r.get('ITEMS') or []): raise MidasError('Case %s has loads already. Take them out with midas_remove_loads.' % C)
        for j, (z, N, m) in enumerate(Lv):
            lo, hi = (Z[j-1] if j else z0), Z[j+1] if j+1 < len(Z) else z; t = (z-lo)/2+(hi-z)/2; top = z+(hi-z)/2-z0; A = wide*t; k2 = float(np.interp(top, (10, 15, 20, 30, 50, 100), K2[q.terrain])); Vz = q.basic_speed*q.k1*k2*q.k3*q.k4; pz = .6*Vz*Vz/1000; Ka = float(np.interp(A, (10, 25, 100), (1, .9, .8))); pd = max(q.Kd*Ka*q.Kc, .7)*pz; F = cf*A*pd; put(p, M, C, d, F, z, N, m, {}, g); R.append({'level_m': z, 'k2': round(k2, 4), 'Vz': round(Vz, 3), 'pd_kN_m2': round(pd, 4), 'area_m2': round(A, 3), 'force_kN': round(F, 3)})
        O[C] = {'base_shear_kN': round(sum(r['force_kN'] for r in R), 3), 'floors': R}
    p.info['wind'] = O; p.info['height_to_width'] = round(H/min(size), 2)
    if H/min(size) > 5: p.warn.append('Height to width is above 5: the building can swing in the wind; IS 875 Part 3 wants a dynamic check (gust factor).')
    p.notes += ['Formulas after IS 875 (Part 3):2015 cl. 6 and 7. The IS books are not in the library of this server: check k-factors, Cf and k2 against your copy.', 'Half of the lowest storey goes straight to the ground. Turning by uneven wind is not included.']
def drift(m, cases, given, base, limit):
    import results
    M = checks.Model(m); z0, Lv = levels(M, given, base); H, D = results.table(m, 'DISPLACEMENTG', cases, last=True); j = {c: next(i for i, h in enumerate(H) if h.upper().startswith(c)) for c in ('NODE', 'LOAD', 'DX', 'DY')}; U = {}; at = {}
    for r in D: U[str(r[j['LOAD']]), int(float(r[j['NODE']]))] = np.array([float(r[j['DX']]), float(r[j['DY']])])
    for z, N, _ in [(z0, [k for k, x in M.X.items() if abs(x[2]-z0) < .005], None)]+Lv: at[z] = {(round(M.X[n][0], 2), round(M.X[n][1], 2)): n for n in N}
    O = {}; worst = 0; zs = list(at); L = sorted({c for c, _ in U})
    for c in L:
        R = []
        for a, b_ in zip(zs, zs[1:]):
            both = [k for k in at[b_] if k in at[a]]
            if not both: raise MidasError('No columns stand straight between %g and %g m.' % (a, b_))
            d = np.array([U[c, at[b_][k]]-U[c, at[a][k]] for k in both]); i = int(np.argmax(abs(d).max(1))); v = float(abs(d).max()); s = int(np.argmax(abs(d).max(0))); q = abs(d[:, s]); r = v/(b_-a)/limit if limit else 0; worst = max(worst, r); f = float(q.max()/q.min()) if q.min() > 1e-9 and d[:, s].min()*d[:, s].max() > 0 else None
            R.append({'storey': '%g to %g m' % (a, b_), 'largest_drift_mm': round(v*1000, 4), 'direction': 'XY'[s], 'at_node': at[b_][both[i]], 'drift_ratio': round(v/(b_-a), 7), 'use_of_limit': round(r, 3), 'largest_to_smallest': round(f, 3) if f else 'changes sign' if len(both) > 1 else None})
        top = [abs(U[c, n]).max() for n in at[zs[-1]].values()]; O[c] = {'top_mm': round(float(max(top))*1000, 4), 'height_over_top': round((zs[-1]-z0)/max(top)) if max(top) > 1e-9 else None, 'storeys': R, 'uneven_floors': [x['storey'] for x in R if isinstance(x['largest_to_smallest'], float) and x['largest_to_smallest'] > 1.5]}
    return {'usable': True, 'limit': limit, 'ok': bool(worst <= 1), 'largest_use_of_limit': round(float(worst), 3), 'cases': O, 'notes': ['Earthquake: IS 1893 (Part 1) allows a storey drift of 0.004 times the height under the design force with factor 1. Wind: height/500 at the top is usual (IS 456, IS 800).', 'uneven_floors: one side moves more than 1.5 times the other: the building twists (IS 1893 Table 5).', 'The result is as good as the stiffness: use cracked stiffness for concrete.']}

# ------------------------------------------------------------------ dynamic forces (machines, blasts, falling loads, people)
class Signal(Strict):
    name: Annotated[str, Field(min_length=1, max_length=20)]; points: Annotated[Optional[list[tuple[float, float]]], Field(min_length=2, max_length=20000, description='[time s, value], time rising')] = None; frequency: Annotated[Optional[float], Field(gt=0, le=500, description='Instead of points: sine with 1 as largest value, Hz')] = None; until: Annotated[Optional[float], Field(gt=0, le=600, description='End of the sine, s')] = None
    @model_validator(mode='after')
    def ok(self):
        if (self.points is None) != (self.frequency is not None) or (self.frequency is None) != (self.until is None): raise ValueError('give points, or frequency with until')
        if self.frequency and self.frequency*self.until > 500: raise ValueError('more than 500 rounds: shorten until')
        return self
class DynCase(Strict): name: Annotated[str, Field(min_length=1, max_length=20)]; end_time: Annotated[float, Field(gt=0, le=1000)]; step: Annotated[float, Field(gt=0, le=1)]; output_every: Annotated[int, Field(ge=1, le=1000)] = 1; method: Literal['modal', 'direct'] = 'modal'; damping: Annotated[float, Field(ge=0, le=30, description='Percent of critical')]; damping_periods: Annotated[Optional[tuple[float, float]], Field(description='Direct integration only')] = None
class DynForce(Strict):
    case: str; signal: str; nodes: Optional[Nums] = None; direction: Optional[Literal['X', 'Y', 'Z']] = None; factor: Annotated[float, Field(description='kN for nodes; factor on the static case otherwise')]; static_case: Annotated[Optional[str], Field(description='Instead of nodes: this static load case changes with time')] = None; start: Annotated[float, Field(ge=0, description='Delay, s')] = 0
    @model_validator(mode='after')
    def ok(self):
        if (self.nodes is None) == (self.static_case is None) or (self.nodes is None) != (self.direction is None): raise ValueError('give nodes with direction, or static_case')
        return self
def dynamic(p, S, C, F, modes, mass_cases):
    import analysis
    p.unit(); use = {f.signal: set() for f in F}; [use[f.signal].add('force' if f.nodes else 'static') for f in F]; cases = {c.name for c in C}; T = {}
    for s in S:
        if len(use.get(s.name, ())) != 1: raise MidasError('Signal %s must be used, and either for nodal forces or for static cases.' % s.name)
        n = int(math.ceil((s.frequency or 0)*(s.until or 0)*40)); P = s.points or [(i/s.frequency/40, math.sin(2*math.pi*i/40)) for i in range(n+1)]
        if any(b_ <= a for (a, _), (b_, _) in zip(P, P[1:])): raise MidasError('Signal %s: time must rise.' % s.name)
        T[s.name] = min(b_[0]-a[0] for a, b_ in zip(P, P[1:]))*(4 if s.frequency else 1); p.named('THFC', 'NAME', s.name, {'DESC': '', 'FUNCTYPE': 1, 'iTYPE': 3 if use[s.name] == {'force'} else 5, 'iMETHOD': 0, 'SCALE': 1, 'GRAV': 9.806, 'aFUNCDATA': [{'TIME': round(a, 8), 'VALUE': round(v, 8)+0.0} for a, v in P]})
    have = {r.get('NAME') for r in p.now('THFC').values()}; names = {r.get('NAME') for r in p.have('STLD').values()}
    for c in C:
        L = [f for f in F if f.case == c.name]
        if not L: raise MidasError('Case %s has no force.' % c.name)
        analysis.timecase(p, c)
        for f in L:
            if f.signal in T and c.step > T[f.signal]*1.0001: p.warn.append('%s: the time step %g s is too long for the signal %s (at most %.4g s).' % (c.name, c.step, f.signal, T[f.signal]))
    for f in F:
        if f.case not in cases or f.signal not in have: raise MidasError('Force: case %s or signal %s is not defined.' % (f.case, f.signal))
        if f.static_case:
            if f.static_case not in names: raise MidasError('Load case %s is not in the model.' % f.static_case)
            p.add('THSL', {'THIS_LCNAME': f.case, 'THIS_FUNCNAME': f.signal, 'SLOAD': f.static_case, 'SCALE': f.factor, 'ATIME': f.start})
        else:
            for n in numbers(p, f.nodes, 'NODE'): p.item('THNL', n, {'THLCNAME': f.case, 'FUNC_NAME': f.signal, 'DIR': f.direction, 'ARRIVAL_TIME': f.start, 'SCALE_FACTOR': f.factor})
    analysis.timemass(p, C, modes, mass_cases); p.notes += ['A machine needs a run long enough for the steady state; compare its frequency with the natural frequencies (midas_analysis_results, eigenvalue): keep it at least 20 to 30 % away.', 'The step should be at most a tenth of the shortest period that matters.']

# ------------------------------------------------------------------ railway bridges
RAIL = {'Broad Gauge-1676mm': (1.676, {'25t 1': ('25t Loading-2008 Combination 1', 617.81895), '25t 2': ('25t Loading-2008 Combination 2', 509.9458), '25t 3': ('25t Loading-2008 Combination 3', 823.7586), '25t 4': ('25t Loading-2008 Combination 4', 490.3325), '25t 5': ('25t Loading-2008 Combination 5', 490.3325),
         'DFC 1': ('DFC Loading Combination 1', 617.81895), 'DFC 2': ('DFC Loading Combination 2', 509.9458), 'DFC 3': ('DFC Loading Combination 3', 823.7586), 'DFC 4': ('DFC Loading Combination 4', 490.3325), 'DFC 5': ('DFC Loading Combination 5', 490.3325), 'MBG 1': ('Modified B.G. Loading 1987-1', 490.3325), 'MBG 2': ('Modified B.G. Loading 1987-2', 490.3325)}),
        'Metre Gauge-1000mm': (1.0, {'MG CoCo': ('2 Co-Co Locomotives', 313.8128), 'MG BoBo': ('2 Bo-Bo Locomotives', 235.3596), 'MG 1929': ('MGML Loading of 1929', 0)})}
class Rail(Strict):
    girder_groups: Annotated[list[str], Field(min_length=1, max_length=30, description='Structure groups of the girders')]; tracks: Annotated[list[float], Field(min_length=1, max_length=4, description='Centre of each track, m from the centre of the girders, + left')]; loadings: Annotated[list[Literal['25t 1', '25t 2', '25t 3', '25t 4', '25t 5', 'DFC 1', 'DFC 2', 'DFC 3', 'DFC 4', 'DFC 5', 'MBG 1', 'MBG 2', 'MG CoCo', 'MG BoBo', 'MG 1929']], Field(min_length=1, description='25t Loading-2008, DFC, Modified B.G. 1987, metre gauge; number = combination')]
    cda: Annotated[Optional[float], Field(ge=0, le=1, description='Dynamic augment as a share; empty = 0.15 + 8/(6+L) of the IRS Bridge Rules')] = None; loaded_length: Annotated[float, Field(gt=0, description='L for the dynamic augment, m')]; cross_beam_group: Optional[str] = None
def rail(p, q):
    d = L_.Deck(p, q.girder_groups)
    if not d.beams: raise MidasError('Tracks need beam elements here.')
    if len(d.G) > 1 and not q.cross_beam_group: raise MidasError('Several girders need cross_beam_group.')
    if q.cross_beam_group: b.lookup(p, 'GRUP', 'NAME', q.cross_beam_group)
    G = {g for g, (_, V) in RAIL.items() if set(q.loadings) & set(V)}
    if len(G) != 1: raise MidasError('Broad gauge and metre gauge cannot be mixed.')
    g = G.pop(); wheel, V = RAIL[g]; code = {str(r.get('CODE')) for r in p.have('MVCD').values()}; cda = min(1, .15+8/(6+q.loaded_length)) if q.cda is None else q.cda
    if code-{'INDIA'}: raise MidasError('The moving load code of the model is %s, not INDIA.' % ', '.join(code))
    if not code: p.add('MVCD', {'CODE': 'INDIA'})
    if len(d.G) > 1 and max(map(abs, q.tracks))+wheel/2 > max(map(abs, d.Y[0]))+1.5: p.warn.append('A rail stands far outside the outer girders.')
    ref = len(d.G)//2; N = ['Track %d' % (i+1) for i in range(len(q.tracks))]
    for n, y in zip(N, q.tracks):
        if any((x.get('COMMON') or {}).get('LL_NAME') == n for x in p.now('LLANID').values()): raise MidasError('Lane "%s" is in the model already.' % n)
        p.add('LLANID', {'COMMON': {'LL_NAME': n, 'LOAD_DIST': 'CROSS' if q.cross_beam_group else 'LANE', 'GROUP_NAME': q.cross_beam_group or '', 'SKEW_START': 0, 'SKEW_END': 0, 'MOVING': 'BOTH', 'WHEEL_SPACE': wheel, 'WIDTH': 0, 'OPT_AUTO_LANE': False, 'ALLOW_WIDTH': 0}, 'LANE_ITEMS': [{'ELEM': d.G[ref][i], 'ECC': r6(d.Y[i][ref]-y), 'SPAN': 0, 'IMPACT_SPAN': 0, 'IMPACT_FACTOR': round(cda, 5)} for i in range(len(d.F))]})
    for k in dict.fromkeys(q.loadings):
        name, pull = V[k]; r = {'SEL_VEHICLE': name, 'TRACTIVE': pull, 'BRAKE_LOCO_RATIO': 25, 'BRAKE_TRAIN_RATIO': 13.4}; p.named('MVHL', 'VEHICLE_LOAD_NAME', k, {'MVLD_CODE': 7, 'STANDARD_CODE': 'IRS: BRIDGE RULES', 'VEHICLE_LOAD_NUM': 1, 'VEHICLE_TYPE_NAME': g, 'VEH_IN': r})
        if any(x.get('LCNAME') == 'Rail '+k for x in p.now('MVLDID').values()): raise MidasError('Moving load case "Rail %s" is in the model already.' % k)
        p.add('MVLDID', {'LCNAME': 'Rail '+k, 'DESC': 'IRS Bridge Rules', 'SCALE_FACTOR': [1, 1, 1, 1], 'NUM_LOADED_LANES': len(N), 'SUB_LOAD_ITEMS': [{'SCALE_FACTOR': 1, 'MIN_NUM_LOADED_LANES': 0, 'MAX_NUM_LOADED_LANES': len(N), 'VEHICLE_CLASS_1': k, 'SELECTED_LANES': N}]})
    if not p.have('MVCTID'): p.add('MVCTID', facts.control(0), 1)
    p.info.update(dynamic_augment=round(cda, 5), tracks=dict(zip(N, q.tracks)), moving_load_cases=['Rail '+k for k in dict.fromkeys(q.loadings)]); p.warn.append('Names and tractive efforts of the trains come from the MIDASIT library; not proven by us on a real model. After the analysis compare one span with the EUDL tables of the IRS Bridge Rules.')
    p.notes += ['Dynamic augment 0.15 + 8/(6+L), at most 1, is for a single track; the Bridge Rules allow less for two and more tracks and with deep ballast (give cda then). The Bridge Rules are not in the library of this server: check the formula against your copy.', 'Every case takes the worst of any number of loaded tracks. Tractive effort, braking and racking force must be given as static loads (midas_general_load).']
