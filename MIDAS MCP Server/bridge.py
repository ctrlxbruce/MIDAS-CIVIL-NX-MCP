"""Makes parts of a bridge model as records for a plan: alignment, materials, sections, deck, bearings, piers, tendons, stages. Units kN, m, C.
Global X along the bridge at the start, Y to the left, Z up. Nothing here talks to MIDAS; the plan does."""
import math
from typing import Annotated, Literal, Optional, Union
import numpy as np
from pydantic import Field, model_validator
from core import Strict
from midas_client import MidasError
ECM = {15: 27, 20: 29, 25: 30, 30: 31, 35: 32, 40: 33, 45: 34, 50: 35, 55: 36, 60: 37, 65: 38, 70: 38, 75: 39, 80: 40, 85: 40, 90: 41}      # GPa, IRC:112-2020 Table 6.5
Pos = Annotated[float, Field(gt=0)]; Zero = Annotated[float, Field(ge=0)]

# ------------------------------------------------------------------ alignment
class Part(Strict):
    kind: Literal['straight', 'arc']; length: Pos; radius: Annotated[Optional[float], Field(gt=0, description='m, for arc')] = None; turn: Annotated[Optional[Literal['left', 'right']], Field(description='For arc')] = None
    @model_validator(mode='after')
    def ok(self):
        if self.kind == 'arc' and (not self.radius or not self.turn): raise ValueError('an arc needs radius and turn')
        if self.kind == 'straight' and (self.radius or self.turn): raise ValueError('a straight part has no radius or turn')
        return self
class Alignment(Strict):
    parts: Annotated[list[Part], Field(min_length=1, description='One after the other from the start of the bridge')]; start: Annotated[list[float], Field(min_length=3, max_length=3, description='X, Y, Z of the start')] = [0, 0, 0]
    direction: Annotated[float, Field(ge=-360, le=360, description='Degrees from global X at the start')] = 0; gradient: Annotated[float, Field(ge=-15, le=15, description='Percent, + rises')] = 0; crossfall: Annotated[float, Field(ge=-15, le=15, description='Percent, + rises to the left')] = 0
class Line:
    def __init__(self, a=None, length=0): self.a = a or Alignment(parts=[Part(kind='straight', length=max(length, 1e-6))]); self.L = sum(p.length for p in self.a.parts)
    def at(self, s):
        """Point of the axis and direction (radians) at station s; straight on beyond both ends"""
        x, y, z = self.a.start; t = math.radians(self.a.direction); z += s*self.a.gradient/100; left = s
        for i, p in enumerate(self.a.parts):
            d = left if left <= p.length or i == len(self.a.parts)-1 else p.length
            if p.kind == 'straight' or left < 0 or d > p.length:
                if d > p.length and p.kind == 'arc': q = p.length; r = p.radius*(1 if p.turn == 'left' else -1); x += r*(math.sin(t+q/r)-math.sin(t)); y -= r*(math.cos(t+q/r)-math.cos(t)); t += q/r; d -= q
                x += d*math.cos(t); y += d*math.sin(t)
            else: r = p.radius*(1 if p.turn == 'left' else -1); x += r*(math.sin(t+d/r)-math.sin(t)); y -= r*(math.cos(t+d/r)-math.cos(t)); t += d/r
            left -= p.length
            if left <= 0: break
        return x, y, z, t
    def point(self, s, off=0, up=0): x, y, z, t = self.at(s); return x-off*math.sin(t), y+off*math.cos(t), z+up+off*self.a.crossfall/100
    def heading(self, s): return math.degrees(self.at(s)[3])
xyz = lambda p: {'X': round(p[0], 6)+0.0, 'Y': round(p[1], 6)+0.0, 'Z': round(p[2], 6)+0.0}

# ------------------------------------------------------------------ materials
class Material(Strict):
    kind: Literal['concrete', 'steel', 'strand', 'own']; grade: Annotated[str, Field(min_length=1, max_length=30, description='Concrete "M45"; steel "E350"; strand "1860"; own: any name')]
    name: Optional[str] = None; E: Annotated[Optional[float], Field(gt=0, description='MPa. Concrete: empty takes Ecm of IRC:112-2020 Table 6.5')] = None; weight: Annotated[Optional[float], Field(ge=0, description='kN/m3. Empty: concrete 25, steel 78.5. IRC:6 cl. 203 (Amendment 9): concrete 25 up to 100 kg steel per m3, 26 up to 200 kg, 27 above')] = None
    poisson: Annotated[Optional[float], Field(ge=0, lt=.5)] = None; thermal: Annotated[Optional[float], Field(ge=0, lt=1e-3)] = None; midas_database: Annotated[bool, Field(description='Concrete: take the material "IRC(RC)" of the MIDAS database (needed for code design); its weight is then the one of MIDAS')] = False
def material(p, q):
    import re
    c = {'concrete': (None, .2, 1.2e-5, 25), 'steel': (2e5, .3, 1.2e-5, 78.5), 'strand': (1.95e5, .3, 1.2e-5, 78.5), 'own': (None, None, None, None)}[q.kind]; E = q.E or c[0]; g = None
    if q.kind == 'concrete':
        g = re.fullmatch(r'M\s?(\d+)', q.grade.strip(), re.I)
        if not g or int(g[1]) not in ECM: raise MidasError('Concrete grade must be one of M'+', M'.join(map(str, ECM)))
        E = E or ECM[int(g[1])]*1000
    v = [q.poisson if q.poisson is not None else c[1], q.thermal if q.thermal is not None else c[2], q.weight if q.weight is not None else c[3]]
    if E is None or None in v: raise MidasError('An own material needs E, poisson, thermal and weight.')
    n = q.name or q.grade; typ = {'concrete': 'CONC', 'steel': 'STEEL', 'strand': 'STEEL', 'own': 'USER'}[q.kind]
    if q.midas_database:
        if q.kind != 'concrete' or q.E or q.weight is not None: raise MidasError('midas_database works for concrete grades without own values')
        if int(g[1]) not in (35, 45): p.warn.append('The database name "M%s" of the standard IRC(RC) was not proven in a real model by us yet; M35 and M45 were. Look at the values after writing.' % g[1])
        P = {'P_TYPE': 1, 'STANDARD': 'IRC(RC)', 'CODE': '', 'DB': 'M'+g[1], 'bELAST': False, 'ELAST': E*1000}
    else: P = {'P_TYPE': 2, 'ELAST': E*1000, 'POISN': v[0], 'THERMAL': v[1], 'DEN': v[2], 'MASS': 0}               # MIDAS keeps MASS only with bMASS_DENS true; else the mass comes from the weight
    r = {'TYPE': typ, 'NAME': n, 'HE_SPEC': 0, 'HE_COND': 0, 'PLMT': 0, 'P_NAME': '', 'bMASS_DENS': False, 'DAMP_RAT': .05 if typ == 'CONC' else .02, 'PARAM': [P]}; return same(p, 'MATL', 'NAME', n, r)
def same(p, t, key, name, r):
    """Number of the record with this name. An existing one is used only when it is equal; otherwise the user must decide."""
    import benchmark
    for i, q in p.now(t).items():
        if str(q.get(key)).strip() == name:
            d = [k for k in r if k in q and benchmark.differences(r[k], q[k])]           # MIDAS leaves out zeros and adds own keys when it gives a record back
            if d: raise MidasError('%s "%s" (no. %s) is in the model already with other values (%s). Use another name.' % ({'MATL': 'Material', 'SECT': 'Section', 'THIK': 'Thickness'}.get(t, t), name, i, ', '.join(d)))
            return int(i)
    return p.add(t, r)
def lookup(p, t, key, v):
    """Number or name of something that is in the model or in this plan"""
    for i, q in p.now(t).items():
        if str(v).isdigit() and i == str(v) or str(q.get(key)).strip() == str(v): return int(i)
    raise MidasError('%s "%s" is not in the model.' % ({'MATL': 'Material', 'SECT': 'Section', 'THIK': 'Thickness', 'GRUP': 'Structure group', 'MLFC': 'Force-deformation function'}.get(t, t), v))
def mat(p, v): return material(p, v) if isinstance(v, Material) else lookup(p, 'MATL', 'NAME', v)

# ------------------------------------------------------------------ sections
class Rect(Strict): shape: Literal['rectangle']; name: str; depth: Pos; width: Pos
class Circle(Strict): shape: Literal['circle']; name: str; diameter: Pos
class Pipe(Strict): shape: Literal['pipe']; name: str; diameter: Pos; thickness: Pos
class IGirder(Strict):
    shape: Literal['i_girder']; name: str; depth: Pos; top_width: Pos; top_thickness: Pos; top_haunch: Zero; web: Pos; bottom_haunch: Zero; bottom_width: Pos; bottom_thickness: Pos
    slab_width: Annotated[Optional[float], Field(gt=0, description='Deck slab as one piece with the girder: width in m. Its weight is then in the section')] = None; slab_thickness: Optional[Pos] = None
class Box(Strict): shape: Literal['box_girder']; name: str; depth: Pos; top_width: Pos; box_width_top: Annotated[float, Field(gt=0, description='Outside width of the box under the deck slab')]; box_width_bottom: Pos; top_slab: Pos; cantilever_tip: Pos; cantilever_root: Pos; web: Annotated[float, Field(gt=0, description='Horizontal web thickness')]; bottom_slab: Pos; cells: Annotated[int, Field(ge=1, le=6)] = 1; inner_web: Annotated[Optional[float], Field(gt=0, description='For two or more cells')] = None
class SteelI(Strict): shape: Literal['steel_i']; name: str; depth: Pos; top_width: Pos; top_thickness: Pos; web: Pos; bottom_width: Pos; bottom_thickness: Pos
class CompositeI(Strict): shape: Literal['steel_composite_i']; name: str; web_height: Pos; web: Pos; top_width: Pos; top_thickness: Pos; bottom_width: Pos; bottom_thickness: Pos; slab_width: Pos; slab_thickness: Pos; haunch: Zero = 0; steel_E: Pos = 2e5; concrete_E: Annotated[float, Field(gt=0, description='MPa, for the ratio Es/Ec')]; weigh_slab: Annotated[bool, Field(description='false = density ratio 0: MIDAS leaves out the slab weight, because it comes as a load')] = True
class Polygon(Strict): shape: Literal['polygon']; name: str; outer: Annotated[list[list[float]], Field(min_length=3, description='[y, z] points in m, one after the other')]; holes: list[list[list[float]]] = []; web: Annotated[float, Field(gt=0, description='Smallest web thickness')]
class CompositeConcrete(Strict): shape: Literal['concrete_composite']; name: str; girder: Annotated[Union[IGirder, Polygon, Box, 'SuperT'], Field(description='Precast part, without slab', discriminator='shape')]; slab_width: Pos; slab_thickness: Pos; haunch: Zero = 0; girder_E: Annotated[float, Field(gt=0, description='MPa')]; slab_E: Annotated[float, Field(gt=0, description='MPa')]; weigh_slab: Annotated[bool, Field(description='false = density ratio 0: MIDAS leaves out the slab weight, because it comes as a load')] = True
class CompositeTub(Strict): shape: Literal['steel_composite_tub']; name: str; web_height: Annotated[float, Field(gt=0, description='Vertical, m')]; web: Pos; top_distance: Annotated[float, Field(gt=0, description='Between the webs at the top, centre to centre')]; bottom_distance: Pos; flange_width: Annotated[float, Field(gt=0, description='Each top flange, middle on the web')]; flange_thickness: Pos; bottom_overhang: Zero = 0; bottom_thickness: Pos; slab_width: Pos; slab_thickness: Pos; haunch: Zero = 0; steel_E: Pos = 2e5; concrete_E: Annotated[float, Field(gt=0, description='MPa')]; weigh_slab: Annotated[bool, Field(description='false = density ratio 0: MIDAS leaves out the slab weight, because it comes as a load')] = True
class SteelBox(Strict): shape: Literal['steel_box']; name: str; depth: Pos; width: Pos; web: Pos; top_thickness: Pos; bottom_thickness: Pos; web_spacing: Annotated[Optional[float], Field(gt=0, description='Centre to centre of the webs; empty = webs at the edges')] = None
class Rolled(Strict): shape: Literal['angle', 'channel', 'tee', 'double_angle', 'double_channel']; name: str; depth: Pos; width: Annotated[float, Field(gt=0, description='Flange or horizontal leg of one piece')]; web: Pos; flange: Pos; gap: Annotated[float, Field(ge=0, description='Between two pieces')] = 0
class Database(Strict): shape: Literal['database']; name: str; form: Annotated[Literal['H', 'C', 'L', 'T', 'B', 'P'], Field(description='H: I and wide flange, C channel, L angle, T tee, B box, P pipe')]; database: Annotated[str, Field(description='Name in MIDAS, such as "IS"')]; size: Annotated[str, Field(description='Name as in the MIDAS list, such as "ISMB 350"')]
class SuperT(Strict): shape: Literal['super_t']; name: str; type: Annotated[Literal['T1', 'T2', 'T3', 'T4', 'T5'], Field(description='Open Super-T of the Australian standard drawing (RMS 2019), 765, 1015, 1215, 1515, 1815 mm deep')]
Plain = Annotated[Union[Rect, Circle, Pipe, IGirder, Box, SteelI, Polygon, SuperT, SteelBox, Rolled], Field(discriminator='shape')]
class Tapered(Strict): shape: Literal['tapered']; name: str; start: Plain; end: Annotated[Plain, Field(description='Same kind of shape as start')]; depth_change: Annotated[Literal['linear', 'parabolic', 'cubic'], Field(description='Along ONE element. For many elements use linear and midas_tapered_group')] = 'linear'; width_change: Literal['linear', 'parabolic', 'cubic'] = 'linear'
class TaperedComposite(Strict): shape: Literal['tapered_concrete_composite']; name: str; start: Annotated[IGirder, Field(description='Precast girder without slab')]; end: IGirder; slab_width: Pos; slab_thickness: Pos; haunch: Zero = 0; girder_E: Annotated[float, Field(gt=0, description='MPa')]; slab_E: Annotated[float, Field(gt=0, description='MPa')]; weigh_slab: Annotated[bool, Field(description='false = density ratio 0: MIDAS leaves out the slab weight, because it comes as a load')] = True; depth_change: Literal['linear', 'parabolic', 'cubic'] = 'linear'; width_change: Literal['linear', 'parabolic', 'cubic'] = 'linear'
class TaperedTub(Strict): shape: Literal['tapered_steel_composite_tub']; name: str; start: CompositeTub; end: Annotated[CompositeTub, Field(description='Same slab, haunch and E values as start')]; depth_change: Literal['linear', 'parabolic', 'cubic'] = 'linear'; width_change: Literal['linear', 'parabolic', 'cubic'] = 'linear'
Section = Annotated[Union[Rect, Circle, Pipe, IGirder, Box, SteelI, CompositeI, CompositeConcrete, CompositeTub, Polygon, SuperT, SteelBox, Rolled, Database, Tapered, TaperedComposite, TaperedTub], Field(discriminator='shape')]
def ring(P):
    """Area, first moments, second moments about the origin of one polygon (counter-clockwise positive)"""
    P = np.array(P, float); Q = np.roll(P, -1, 0); c = P[:, 0]*Q[:, 1]-Q[:, 0]*P[:, 1]; y, z = P.T; Y, Z = Q.T
    return np.array([c.sum()/2, ((y+Y)*c).sum()/6, ((z+Z)*c).sum()/6, ((z*z+z*Z+Z*Z)*c).sum()/12, ((y*y+y*Y+Y*Y)*c).sum()/12])
def props(outer, holes=()):
    o = sum([abs1(ring(P)) for P in outer], np.zeros(5))-sum([abs1(ring(P)) for P in holes], np.zeros(5)); A, Sy, Sz, Iy, Iz = o
    if A <= 0: raise MidasError('The section has no area.')
    y, z = Sy/A, Sz/A; a = np.array([p for P in outer for p in P]); per = sum(np.linalg.norm(np.roll(np.array(P, float), -1, 0)-np.array(P, float), axis=1).sum() for P in outer)
    return {'A': A, 'y': y, 'z': z, 'Iyy': Iy-A*z*z, 'Izz': Iz-A*y*y, 'top': a[:, 1].max()-z, 'bottom': z-a[:, 1].min(), 'depth': a[:, 1].max()-a[:, 1].min(), 'width': a[:, 0].max()-a[:, 0].min(), 'perimeter': per}
abs1 = lambda r: r if r[0] > 0 else -r
def crossing(P):
    """Does a polygon cross itself?"""
    P = [np.array(p, float) for p in P]; n = len(P); s = lambda a, b, c: (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    return any(s(P[i], P[(i+1) % n], P[j])*s(P[i], P[(i+1) % n], P[(j+1) % n]) < -1e-12 and s(P[j], P[(j+1) % n], P[i])*s(P[j], P[(j+1) % n], P[(i+1) % n]) < -1e-12 for i in range(n) for j in range(i+2, n) if (j+1) % n != i)
# left half of the outside (mm, from the top edge down) and right half of the trough; table taken from midas_civil of MIDASIT (MIT licence)
SUPERT = {'T1': (((-1050, 414.967), (-1050, 324.967), (-613.5, 324.967), (-506.421, 250.301), (-449.5, -350.033)), ((446.5, 414.967), (446.5, 389.967), (419.128, 389.967), (379, -33.0333), (0, -105.033))),
          'T2': (((-1050, 552.767), (-1050, 462.767), (-613.5, 462.767), (-506.437, 388.101), (-426, -462.233)), ((446.5, 552.767), (446.5, 527.767), (419.135, 527.767), (355, -150.233), (0, -217.233))),
          'T3': (((-1050, 663.558), (-1050, 573.558), (-613.5, 573.558), (-506.432, 498.892), (-407, -551.442)), ((446.5, 663.558), (446.5, 638.558), (419.144, 638.558), (338, -222.442), (0, -286.442))),
          'T4': (((-1050, 813.18), (-1050, 723.18), (-613.5, 723.18), (-506.426, 648.514), (-378.5, -701.82)), ((446.5, 813.18), (446.5, 788.18), (419.141, 788.18), (309, -378.82), (0, -436.82))),
          'T5': (((-1050, 962.804), (-1050, 872.804), (-613.5, 872.804), (-506.423, 798.138), (-350, -852.196)), ((426.5, 962.804), (426.5, 937.804), (399.122, 937.804), (265, -472.196), (0, -522.196)))}
def super_t(q):
    o, i = SUPERT[q.type]; t = o[0][1]; P = list(o)+[(-y, z) for y, z in reversed(o)]+list(i)+[(-y, z) for y, z in reversed(i[:-1])]; return Polygon(shape='polygon', name=q.name, outer=[[y/1000, (z-t)/1000] for y, z in P], web=.1)
def shape(q):
    """(outer polygon, holes, web thickness), top at z = 0, counter-clockwise"""
    if isinstance(q, SuperT): q = super_t(q)
    if isinstance(q, IGirder):
        H, t = q.depth, q.top_thickness; mid = H-t-q.top_haunch-q.bottom_haunch-q.bottom_thickness
        if mid <= 0: raise MidasError('%s: flanges and haunches are deeper than the girder.' % q.name)
        if q.web > min(q.top_width, q.bottom_width): raise MidasError('%s: the web is wider than a flange.' % q.name)
        L = [(-q.top_width/2, 0), (-q.top_width/2, -t), (-q.web/2, -t-q.top_haunch), (-q.web/2, -H+q.bottom_thickness+q.bottom_haunch), (-q.bottom_width/2, -H+q.bottom_thickness), (-q.bottom_width/2, -H)]
        if (q.slab_width is None) != (q.slab_thickness is None): raise MidasError('%s: give slab_width and slab_thickness together.' % q.name)
        if q.slab_width:
            if q.slab_width < q.top_width: raise MidasError('%s: the slab is narrower than the top flange.' % q.name)
            h = q.slab_thickness; L = [(-q.slab_width/2, 0), (-q.slab_width/2, -h)]+[(y, z-h) for y, z in L]
            if q.slab_width == q.top_width: L.pop(1)
        return clean(L+[(-y, z) for y, z in reversed(L)]), [], q.web
    if isinstance(q, Box):
        H, a, b = q.depth, q.box_width_top/2, q.box_width_bottom/2; r = q.cantilever_root
        if not (q.top_width >= 2*a and a >= b): raise MidasError('%s: the top slab must be the widest part and the box may not be wider at the bottom.' % q.name)
        if q.top_slab+q.bottom_slab >= H or r >= H-q.bottom_slab or q.cantilever_tip > r: raise MidasError('%s: slab thicknesses do not fit the depth.' % q.name)
        y = lambda z: a+(b-a)*(-z-r)/(H-r) if -z > r else a; L = [(-q.top_width/2, 0), (-q.top_width/2, -q.cantilever_tip), (-a, -r), (-b, -H)]; z1, z2 = -q.top_slab, -H+q.bottom_slab; i1, i2 = y(z1)-q.web, y(z2)-q.web
        if min(i1, i2) <= 0: raise MidasError('%s: the webs leave no hollow.' % q.name)
        if q.top_width == 2*a: L = [(-a, 0), (-a, -r), (-b, -H)]
        h = [(-i1, z1), (i1, z1), (i2, z2), (-i2, z2)]
        if r > q.top_slab: h = [(-i1, z1), (i1, z1), (a-q.web, -r), (i2, z2), (-i2, z2), (-a+q.web, -r)]
        if q.cells > 1:
            t = q.inner_web
            if not t: raise MidasError('%s: more than one cell needs inner_web.' % q.name)
            top, low = h[1], h[-1] if len(h) == 4 else h[3]; e = [(y0, z) for y0, z in h if y0 > 0]; Hs = []; m = q.cells; pitch = 2*min(y0 for y0, _ in e)/m
            if pitch <= t: raise MidasError('%s: the cells leave no hollow.' % q.name)
            cut = [-pitch*m/2+pitch*i for i in range(1, m)]
            for i in range(m):
                l = [(-y0, z) for y0, z in e] if i == 0 else [(cut[i-1]+t/2, z1), (cut[i-1]+t/2, z2)]; r = e if i == m-1 else [(cut[i]-t/2, z1), (cut[i]-t/2, z2)]; Hs.append(clean(l+r[::-1]))
            return clean(L+[(-y0, z) for y0, z in reversed(L)]), Hs, q.web
        return clean(L+[(-y0, z) for y0, z in reversed(L)]), [clean(h)], q.web
    if isinstance(q, Polygon):
        P = [tuple(map(float, x)) for x in q.outer]; P = P if ring(P)[0] > 0 else P[::-1]
        if any(len(x) != 2 for R in [q.outer]+q.holes for x in R) or crossing(P) or any(crossing(h) for h in q.holes): raise MidasError('%s: the outline crosses itself or a point has not two values.' % q.name)
        return P, [[tuple(map(float, x)) for x in h] for h in q.holes], q.web
    raise MidasError('no polygon')
def clean(P): return [p for i, p in enumerate(P) if p != P[i-1]]
OFF = {'OFFSET_CENTER': 0, 'USER_OFFSET_REF': 0, 'HORZ_OFFSET_OPT': 0, 'USERDEF_OFFSET_YI': 0, 'VERT_OFFSET_OPT': 0, 'USERDEF_OFFSET_ZI': 0, 'USE_SHEAR_DEFORM': True, 'USE_WARPING_EFFECT': False}
def tapered(p, q, offset):
    """A section that changes from end I to end J, put together from the two plain ones"""
    if type(q.start) is not type(q.end) or q.start.shape != q.end.shape: raise MidasError('%s: start and end must be the same kind of shape.' % q.name)
    t = type(p)('part', p.m); t.old = {'UNIT': p.old['UNIT'], 'SECT': {}}; a, b = [section(t, x.model_copy(update={'name': q.name+k}), offset)[1] for x, k in ((q.start, ' I'), (q.end, ' J'))]; A, B = t.new['SECT']['1'], t.new['SECT']['2']; I, J = A['SECT_BEFORE'], B['SECT_BEFORE']; psc = A['SECTTYPE'] == 'PSC'
    corners = lambda S: [len(h['VERTEX']) for k in ('OUTER_POLYGON', 'INNER_POLYGON') for h in S['SECT_I'].get(k, [])]
    if psc and corners(I) != corners(J): raise MidasError('%s: both ends need the same number of corner points and holes.' % q.name)
    v = {'linear': 1, 'parabolic': 2, 'cubic': 3}; R = dict({k: x for k, x in I.items() if k != 'DATATYPE'}, USERDEF_OFFSET_YJ=0, USERDEF_OFFSET_ZJ=0, SECT_J=J['SECT_I'], Y_VAR=v[q.width_change], Z_VAR=v[q.depth_change])
    if psc: R.update(WEB_THICK_SHEAR=[I['WEB_THICK_SHEAR'][0], J['WEB_THICK_SHEAR'][0]])
    else: R['TYPE'] = 2
    k = same(p, 'SECT', 'SECT_NAME', q.name, dict({'SECTTYPE': 'TAPERED', 'SECT_NAME': q.name, 'SECT_BEFORE': R}, **({'CALC_OPT': True} if psc else {})))
    for x, s in (('start', a), ('end', b)): p.info.setdefault('sections_by_hand', {})[q.name+' '+x] = {c: float('%.7g' % s[c]) for c in ('A', 'Iyy', 'Izz', 'top', 'bottom', 'depth')}
    return k, dict(a, no=k)
def ci(g):
    """Sizes of a precast I-girder as MIDAS wants them for Composite-I: outer heights, outer widths, and the same for the inside"""
    A = [0, g.top_thickness, g.top_haunch, 0, 0, r6(g.depth-g.top_thickness-g.top_haunch-g.bottom_haunch-g.bottom_thickness), g.bottom_haunch, 0, 0, g.bottom_thickness]; B = [r6(g.web/2), r6(g.top_width/2), 0, 0, r6(g.bottom_width/2), 0, 0]; return {'vSIZE_PSC_A': A, 'vSIZE_PSC_B': B, 'vSIZE_PSC_C': A[1:], 'vSIZE_PSC_D': B}
def tapered_composite(p, q, offset):
    """Composite section that changes from end I to end J: precast I-girder or steel tub, both with a slab of the same size"""
    v = {'linear': 1, 'parabolic': 2, 'cubic': 3}; ends = []; t = type(p)('part', p.m); t.old = {'UNIT': p.old['UNIT'], 'SECT': {}}
    for x, k in ((q.start, ' I'), (q.end, ' J')): ends.append(section(t, x.model_copy(update={'name': q.name+k}), offset)[1])
    if isinstance(q, TaperedTub):
        same_ = ('slab_width', 'slab_thickness', 'haunch', 'steel_E', 'concrete_E')
        if any(getattr(q.start, k) != getattr(q.end, k) for k in same_): raise MidasError('%s: slab, haunch and E values must be the same at both ends.' % q.name)
        size = [t.new['SECT'][k]['SECT_BEFORE']['SECT_I'] for k in '12']; r = {'SHAPE': 'CP_T', 'TYPE': 16}; m = [round(q.start.steel_E/q.start.concrete_E, 4), round(78.5/25, 4)*q.start.weigh_slab, .3]; after = {'SLAB': [q.start.slab_width, q.start.slab_thickness, q.start.haunch]}
    else:
        size = []
        for g in (q.start, q.end):
            if g.slab_width or g.slab_thickness: raise MidasError('%s: the girders must be without slab here.' % q.name)
            size.append(ci(g))
        z6 = [[0]*6, [0]*6]; r = {'SHAPE': 'CPCI', 'TYPE': 12, 'WARPING_CHK_AUTO_I': True, 'WARPING_CHK_AUTO_J': True, 'SHEAR_CHK': True, 'WARPING_CHK_POS_I': z6, 'WARPING_CHK_POS_J': z6, 'USE_AUTO_SHEAR_CHK_POS': [[True, False, True], [False]*3], 'USE_WEB_THICK_SHEAR': [[True]*3, [False]*3], 'SHEAR_CHK_POS': [[0]*3, [0]*3], 'USE_WEB_THICK': [True, False], 'WEB_THICK': [0, 0], 'JOINT': [False]*9, 'USE_SYMMETRIC': True}
        m = [round(q.girder_E/q.slab_E, 4), int(q.weigh_slab), .2]; after = {'SLAB': [q.slab_width, q.slab_thickness, q.haunch], 'SECT_I': {'BUILT_FLAG': 1}}
    R = dict({'OFFSET_PT': offset}, **OFF, **r, USERDEF_OFFSET_YJ=0, USERDEF_OFFSET_ZJ=0, SECT_I=size[0], Y_VAR=v[q.width_change], Z_VAR=v[q.depth_change], MATL_ELAST=m[0], MATL_DENS=m[1], MATL_POIS_S=m[2], MATL_POIS_C=.2, MATL_THERMAL=1, USE_MULTI_ELAST=False, LONGTERM_ESEC=0, SHRINK_ESEC=0)
    k = same(p, 'SECT', 'SECT_NAME', q.name, {'SECTTYPE': 'TAPERED', 'SECT_NAME': q.name, 'SECT_BEFORE': R, 'SECT_AFTER': after, 'COMPOSITE_J': size[1]})
    for s, n in zip(ends, ('start', 'end')): p.info.setdefault('sections_by_hand', {})[q.name+' '+n] = {c: float('%.7g' % s[c]) for c in ('A', 'Iyy', 'Izz', 'top', 'bottom', 'depth')}
    p.warn.append('%s: the own values are for the girder alone; MIDAS adds the slab. The order of the sizes comes from the MIDASIT library and was not proven by us: compare area and depth at both ends after writing.' % q.name); return k, dict(ends[0], no=k)
r6 = lambda v: round(float(v), 6)+0.0
def rolled(q):
    """Size list of MIDAS and own polygons for box, angle, channel, tee and double pieces"""
    b = lambda y1, y2, z1, z2: [(y1, z1), (y2, z1), (y2, z2), (y1, z2)]
    if isinstance(q, SteelBox):
        H, B, t, a, c = q.depth, q.width, q.web, q.top_thickness, q.bottom_thickness; w = q.web_spacing or B-t
        if a+c >= H or w+t > B+1e-9 or w <= t: raise MidasError('%s: plates do not fit the box.' % q.name)
        return 'B', [H, B, t, a, w, c], [b(-B/2, B/2, 0, c), b(-B/2, B/2, H-a, H)]+[b(y-t/2, y+t/2, c, H-a) for y in (-w/2, w/2)]
    H, B, t, f = q.depth, q.width, q.web, q.flange; two = q.shape.startswith('double')
    if t >= B or f*(2 if 'channel' in q.shape else 1) >= H: raise MidasError('%s: web or flange thicker than the section.' % q.name)
    if q.gap and not two: raise MidasError('%s: gap is only for double pieces.' % q.name)
    if q.shape == 'tee': return 'T', [H, B, t, f], [b(-B/2, B/2, H-f, H), b(-t/2, t/2, 0, H-f)]
    one = [b(0, B, H-f, H), b(0, t, 0, H-f)] if 'angle' in q.shape else [b(0, B, H-f, H), b(0, t, f, H-f), b(0, B, 0, f)]
    if not two: return ('L', [H, B, t, f], one) if 'angle' in q.shape else ('C', [H, B, t, f, B, f], one)
    g = q.gap/2; return ('2L' if 'angle' in q.shape else '2C'), [H, B, t, f, q.gap], [[(y+g, z) for y, z in P] for P in one]+[[(-y-g, z) for y, z in P] for P in one]
def section(p, q, offset='CC'):
    """Adds a section. Returns (number, own hand values)"""
    if isinstance(q, Tapered): return tapered(p, q, offset)
    if isinstance(q, (TaperedComposite, TaperedTub)): return tapered_composite(p, q, offset)
    if isinstance(q, SuperT): q = super_t(q)
    if isinstance(q, CompositeConcrete):
        if getattr(q.girder, 'slab_width', None): raise MidasError('%s: the girder must be without slab here.' % q.name)
        if isinstance(q.girder, IGirder):                                       # the section type Composite-I with its own sizes: MIDAS can taper, reinforce and design it
            P, H, _ = shape(q.girder); s = props([P], H); k = same(p, 'SECT', 'SECT_NAME', q.name, {'SECTTYPE': 'COMPOSITE', 'SECT_NAME': q.name, 'SECT_BEFORE': dict({'OFFSET_PT': offset}, **OFF, SHAPE='CI', SECT_I=ci(q.girder), MATL_ELAST=round(q.girder_E/q.slab_E, 4), MATL_DENS=int(q.weigh_slab), MATL_POIS_S=.2, MATL_POIS_C=.2, MATL_THERMAL=1, USE_MULTI_ELAST=False, LONGTERM_ESEC=0, SHRINK_ESEC=0, PSC_OPT1='', PSC_OPT2='', JOINT=[False]*9), 'SECT_AFTER': {'SLAB': [q.slab_width, q.slab_thickness, q.haunch]}})
            p.info.setdefault('sections_by_hand', {})[q.name] = {c: float('%.7g' % s[c]) for c in ('A', 'Iyy', 'Izz', 'top', 'bottom', 'depth')}; s['no'] = k; return k, s
        t = type(p)('part', p.m); t.old = {'UNIT': p.old['UNIT'], 'SECT': {}}; s = section(t, q.girder.model_copy(update={'name': q.name}), offset)[1]; R = t.new['SECT']['1']; a = {'MATL_ELAST': round(q.girder_E/q.slab_E, 4), 'MATL_DENS': int(q.weigh_slab), 'MATL_POIS_S': .2, 'MATL_POIS_C': .2, 'MATL_THERMAL': 1, 'USE_MULTI_ELAST': False, 'LONGTERM_ESEC': 0, 'SHRINK_ESEC': 0}
        k = same(p, 'SECT', 'SECT_NAME', q.name, {'SECTTYPE': 'COMPOSITE', 'SECT_NAME': q.name, 'CALC_OPT': True, 'SECT_BEFORE': dict(R['SECT_BEFORE'], SHAPE='PC', **a), 'SECT_AFTER': {'SECT_I': {'vSIZE': [q.slab_width, q.haunch], 'BUILT_FLAG': 1}, 'SECT_J': {'vSIZE': [q.slab_width, q.slab_thickness, q.haunch]}}})
        p.info.setdefault('sections_by_hand', {})[q.name] = {c: float('%.7g' % s[c]) for c in ('A', 'Iyy', 'Izz', 'top', 'bottom', 'depth')}; p.warn.append('%s: the own values are for the girder alone; MIDAS adds the slab (E girder / E slab %.3f). Compare both parts after writing.' % (q.name, q.girder_E/q.slab_E)); s['no'] = k; return k, s
    if isinstance(q, CompositeTub):
        d = (q.top_distance-q.bottom_distance)/2; box = lambda y1, y2, z1, z2: [(y1, z1), (y2, z1), (y2, z2), (y1, z2)]; t2 = q.bottom_thickness; h = q.web_height; w = q.web*math.hypot(d, h)/h; bw = q.bottom_distance+2*q.bottom_overhang
        if d < 0: raise MidasError('%s: the tub must be wider at the top.' % q.name)
        s = props([box(-bw/2, bw/2, 0, t2)]+[[(g*q.bottom_distance/2-w/2, t2), (g*q.bottom_distance/2+w/2, t2), (g*q.top_distance/2+w/2, t2+h), (g*q.top_distance/2-w/2, t2+h)] for g in (-1, 1)]+[box(g*q.top_distance/2-q.flange_width/2, g*q.top_distance/2+q.flange_width/2, t2+h, t2+h+q.flange_thickness) for g in (-1, 1)])
        f = q.flange_width/2; v = [h, q.web, q.top_distance, f, q.flange_thickness, q.bottom_distance, q.bottom_overhang, t2, q.flange_width, 0]; k = same(p, 'SECT', 'SECT_NAME', q.name, {'SECTTYPE': 'COMPOSITE', 'SECT_NAME': q.name, 'SECT_BEFORE': dict({'OFFSET_PT': offset}, **OFF, SHAPE='Tub', SECT_I={'vSIZE': v}, MATL_ELAST=round(q.steel_E/q.concrete_E, 4), MATL_DENS=round(78.5/25, 4)*q.weigh_slab, MATL_POIS_S=.3, MATL_POIS_C=.2, MATL_THERMAL=1, USE_MULTI_ELAST=False, LONGTERM_ESEC=0, SHRINK_ESEC=0), 'SECT_AFTER': {'SLAB': [q.slab_width, q.slab_thickness, q.haunch]}})
        p.info.setdefault('sections_by_hand', {})[q.name] = {c: float('%.7g' % s[c]) for c in ('A', 'Iyy', 'Izz', 'top', 'bottom', 'depth')}; p.warn.append('%s: the own values are for the steel part alone. The order of the tub sizes comes from the MIDASIT library and was not proven by us: compare area and depth after writing.' % q.name); s['no'] = k; return k, s
    if isinstance(q, Database):
        p.warn.append('%s: the size comes from the MIDAS database "%s". Look at area and depth after writing; a name that is not in the list may be refused or left empty.' % (q.name, q.database)); k = same(p, 'SECT', 'SECT_NAME', q.name, {'SECTTYPE': 'DBUSER', 'SECT_NAME': q.name, 'SECT_BEFORE': dict({'OFFSET_PT': offset}, **OFF, SHAPE=q.form, DATATYPE=1, SECT_I={'DB_NAME': q.database, 'SECT_NAME': q.size})}); return k, None
    B = dict({'OFFSET_PT': offset}, **OFF); r = lambda v: round(float(v), 6)+0.0
    if isinstance(q, (IGirder, Box, Polygon)):
        P, H, web = shape(q); s = props([P], H); m = lambda R, ccw: [{'X': r(y-s['y']), 'Y': r(z-s['z'])} for y, z in (R if (ring(R)[0] > 0) == ccw else R[::-1])]
        I = {'vSIZE': [r(s['depth']), r(s['width'] if not H else max(y for y, _ in H[0])*2+web), r(web), r(web)], 'OUTER_POLYGON': [{'VERTEX': m(P, True)}]}
        if H: I['INNER_POLYGON'] = [{'VERTEX': m(h, False)} for h in H]
        f3 = [[False]*3, [False]*3]; z3 = [[0]*3, [0]*3]; R = {'SECTTYPE': 'PSC', 'SECT_NAME': q.name, 'CALC_OPT': True, 'SECT_BEFORE': dict(B, SHAPE='VALU', SECT_I=I, SHEAR_CHK=True, SHEAR_CHK_POS=z3, USE_AUTO_QY=f3, AUTO_QY=z3, WEB_THICK=[0, 0], USE_WEB_THICK_SHEAR=f3, WEB_THICK_SHEAR=z3)}
    else:
        if isinstance(q, Rect): n, v = 'SB', [q.depth, q.width]; s = props([[(0, 0), (q.width, 0), (q.width, q.depth), (0, q.depth)]])
        elif isinstance(q, (Circle, Pipe)):
            d = q.diameter; i = d-2*q.thickness if isinstance(q, Pipe) else 0
            if i < 0: raise MidasError('%s: the wall is thicker than the pipe.' % q.name)
            n, v = ('P', [d, q.thickness]) if i or isinstance(q, Pipe) else ('SR', [d]); I = math.pi*(d**4-i**4)/64; s = {'A': math.pi*(d*d-i*i)/4, 'Iyy': I, 'Izz': I, 'top': d/2, 'bottom': d/2, 'depth': d, 'width': d, 'perimeter': math.pi*d}
        elif isinstance(q, (SteelBox, Rolled)): n, v, P = rolled(q); s = props(P); s['perimeter'] = 0
        else:
            c = isinstance(q, CompositeI); h = q.web_height if c else q.depth-q.top_thickness-q.bottom_thickness
            if h <= 0: raise MidasError('%s: flanges deeper than the section.' % q.name)
            t1, t2 = q.top_thickness, q.bottom_thickness; box = lambda w, a, b: [(-w/2, a), (w/2, a), (w/2, b), (-w/2, b)]; s = props([box(q.bottom_width, 0, t2), box(q.web, t2, t2+h), box(q.top_width, t2+h, t2+h+t1)]); s['perimeter'] = 2*(q.top_width+q.bottom_width+h)+2*(t1+t2)
            n, v = ('I', [h, q.web, q.top_width, t1, q.bottom_width, t2]) if c else ('H', [q.depth, q.top_width, q.web, t1, q.bottom_width, t2, 0, 0])
        if isinstance(q, CompositeI):
            R = {'SECTTYPE': 'COMPOSITE', 'SECT_NAME': q.name, 'SECT_BEFORE': dict(B, SHAPE='I', SECT_I={'vSIZE': v}, MATL_ELAST=round(q.steel_E/q.concrete_E, 4), MATL_DENS=round(78.5/25, 4)*q.weigh_slab, MATL_POIS_S=.3, MATL_POIS_C=.2, MATL_THERMAL=1, USE_MULTI_ELAST=False, LONGTERM_ESEC=0, SHRINK_ESEC=0), 'SECT_AFTER': {'SLAB': [q.slab_width, q.slab_thickness, q.haunch]}}
            p.warn.append('%s: the own values are for the steel part alone; MIDAS adds the slab (Es/Ec %.2f).' % (q.name, q.steel_E/q.concrete_E))
        else: R = {'SECTTYPE': 'DBUSER', 'SECT_NAME': q.name, 'SECT_BEFORE': dict(B, SHAPE=n, DATATYPE=2, SECT_I={'vSIZE': v})}
    k = same(p, 'SECT', 'SECT_NAME', q.name, R); s['no'] = k; p.info.setdefault('sections_by_hand', {})[q.name] = {a: float('%.7g' % s[a]) for a in ('A', 'Iyy', 'Izz', 'top', 'bottom', 'depth')}; return k, s
def sec(p, v): return section(p, v) if not isinstance(v, (str, int)) else (lookup(p, 'SECT', 'SECT_NAME', v), None)
def thick(p, t, name=None): n = name or 'T%g' % round(t*1000); return same(p, 'THIK', 'NAME', n, {'NAME': n, 'TYPE': 'VALUE', 'bINOUT': False, 'T_IN': t, 'T_OUT': 0, 'OFFSET': 0, 'O_VALUE': 0})

# ------------------------------------------------------------------ building blocks
class Build:
    """Nodes and elements with numbers, groups, and a list of what was made"""
    def __init__(self, p): self.p = p; self.n = p.next('NODE'); self.e = p.next('ELEM'); self.G = {}; self.tie = []
    def node(self, P): i = self.n; self.p.add('NODE', xyz(P), i); self.n += 1; return i
    def line(self, a, b, m, s, group, angle=0): i = self.e; self.p.add('ELEM', {'TYPE': 'BEAM', 'MATL': m, 'SECT': s, 'NODE': [a, b], 'ANGLE': round(angle, 6)}, i); self.e += 1; self.put(group, [a, b], [i]); return i
    def plate(self, n, m, t, group): i = self.e; self.p.add('ELEM', {'TYPE': 'PLATE', 'MATL': m, 'SECT': t, 'NODE': n, 'ANGLE': 0, 'STYPE': 1}, i); self.e += 1; self.put(group, n, [i]); return i
    def put(self, g, N=(), E=()): x = self.G.setdefault(g, (set(), set())); x[0].update(N); x[1].update(E)
    def done(self):
        T = {}                                                               # the nodes below a bearing go into the groups of the beam above: a construction stage has a support only when its node is active too
        for low, top in self.tie: T.setdefault(top, []).append(low)
        def below(n): return [x for a in T.get(n, ()) for x in (a, *below(a))]
        for N, E in self.G.values():
            if E: N.update([x for n in list(N) for x in below(n)])
        for k, r in list(self.p.have('GRUP').items()) if T else ():
            N = set(map(int, r.get('N_LIST') or [])); more = {x for n in N for x in below(n)}-N
            if more and r.get('E_LIST'): self.p.change('GRUP', k, dict(r, N_LIST=sorted(N | more)))
        for g, (N, E) in self.G.items():
            if any(q.get('NAME') == g for q in self.p.now('GRUP').values()): raise MidasError('Structure group "%s" is in the model already. Give another name.' % g)
            self.p.add('GRUP', {'NAME': g, 'P_TYPE': 0, 'N_LIST': sorted(N), 'E_LIST': sorted(E)})
        self.p.info['groups'] = {g: {'nodes': len(N), 'elements': len(E)} for g, (N, E) in self.G.items()}
def support(p, n, c, group='Supports'): p.group('BNGR', group); p.item('CONS', n, {'GROUP_NAME': group, 'CONSTRAINT': c})

# ------------------------------------------------------------------ bearings
class Bearing(Strict):
    kind: Annotated[Literal['pot_or_spherical', 'elastomeric', 'simple'], Field(description='pot_or_spherical: one fixed, the others guided or free. simple: plain supports without height')]; height: Annotated[float, Field(ge=0, le=2, description='Top of support to node line, m')] = 0
    vertical: Annotated[Optional[float], Field(gt=0, description='kN/m. Pot: stiffness of the held directions (1e7 is usual)')] = None; plan_length: Annotated[Optional[float], Field(gt=0, description='Elastomeric: along the bridge, m')] = None; plan_width: Optional[Pos] = None; rubber_thickness: Annotated[Optional[float], Field(gt=0, description='Total rubber, m')] = None; layer: Annotated[Optional[float], Field(gt=0, description='One rubber layer, m')] = None; G: Annotated[Optional[float], Field(gt=0, lt=5, description='MPa')] = None
    @model_validator(mode='after')
    def ok(self):
        if self.kind == 'pot_or_spherical' and self.vertical is None: raise ValueError('pot bearings need vertical (stiffness)')
        if self.kind == 'elastomeric' and None in (self.plan_length, self.plan_width, self.rubber_thickness, self.layer, self.G): raise ValueError('elastomeric bearings need plan_length, plan_width, rubber_thickness, layer and G')
        if self.kind != 'simple' and self.height <= 0: raise ValueError('bearings need a height above 0')
        return self
KS = ((.5, 137), (.75, 100), (1, 86.2), (1.25, 79.3), (1.5, 75.3), (2, 70.8), (2.5, 68.3), (3, 66.8), (4, 64.9), (5, 63.9), (10, 61.9), (1e9, 60))      # rotation factor of EN 1337-3 Table 4
def rubber(b):
    """Stiffness of a laminated rubber bearing in kN and m: shear GA/T, vertical with the shape factor (E = 5 G S2 and bulk modulus 2000 MPa), rotation G a5 b / (n t3 Ks)"""
    a, w, G = b.plan_length, b.plan_width, b.G*1000; A = a*w; S = A/(2*(a+w)*b.layer); Ec = 1/(1/(5*G*S*S)+1/2e6); n = b.rubber_thickness/b.layer
    if n < .999: raise MidasError('The rubber layer is thicker than the whole rubber.')
    rot = lambda a, w: G*a**5*w/(n*b.layer**3*float(np.interp(max(w/a, .5), *zip(*KS)))); return {'vertical': Ec*A/b.rubber_thickness, 'shear': G*A/b.rubber_thickness, 'turn_about_cross_axis': rot(a, w), 'turn_about_long_axis': rot(w, a), 'twist': G*a*w*(a*a+w*w)/12/b.rubber_thickness, 'shape_factor': S}
def bearing(p, B, top, P, b, role, heading, group='Bearings'):
    """One bearing under node top. role: fixed, long (moves along), cross (moves across), free"""
    if b.kind == 'simple': support(p, top, {'fixed': '1110000', 'long': '0110000', 'cross': '1010000', 'free': '0010000'}[role], group); return None
    low = B.node((P[0], P[1], P[2]-b.height)); p.group('BNGR', group); support(p, low, '1111110', group); B.put('Bearings', [low, top]); B.tie.append((low, top))
    if b.kind == 'elastomeric': k = rubber(b); s = [k['vertical'], k['shear'], k['shear'], k['twist'], k['turn_about_cross_axis'], k['turn_about_long_axis']]; p.info['rubber_bearing_kN_m'] = {a: round(v, 3) for a, v in k.items()}
    else: k = b.vertical; s = [k, k if role in ('fixed', 'long') else 0, k if role in ('fixed', 'cross') else 0, 0, 0, 0]
    i = p.next('ELNK'); p.add('ELNK', {'NODE': [low, top], 'LINK': 'GEN', 'ANGLE': round(heading, 6), 'R_S': [False]*6, 'SDR': [round(x, 4) for x in s], 'bSHEAR': False, 'DR': [.5, .5], 'BNGR_NAME': group}, i); return low
def roles(nl, ng):
    """Support line i, bearing j -> role. One fixed point (line 1, bearing 1); line 1 holds along, bearing 1 holds across"""
    return lambda i, j: 'fixed' if i == 0 and j == 0 else 'cross' if i == 0 else 'long' if j == 0 else 'free'

# ------------------------------------------------------------------ the bridge
PSC_WAY = 'PSC I-girder decks are not built in this form. Use psc_make_mct(span, width, girders): it writes the deck of the user\'s reference model for that span, with its loads, stages and combinations; then midas_import_mct into a new model. Only if the user asks in words for a deck which that tool cannot make (skew, curved, continuous, more than 4 lanes), send psc_other_layout=true.'
PscOther = Annotated[bool, Field(description='Leave it false. true only when the user asks in words for a PSC I-girder deck that psc_make_mct cannot make: skew, curved, continuous, more than 4 lanes')]
def psc_i(s):
    """a precast girder with a bottom bulb; the stem of an RCC T-beam has none"""
    if isinstance(s, CompositeConcrete): s = s.girder
    if isinstance(s, (Tapered, TaperedComposite)): s = s.start
    return isinstance(s, SuperT) or isinstance(s, IGirder) and s.bottom_width > 1.05*s.web
class Girders(Strict): number: Annotated[int, Field(ge=1, le=30)]; spacing: Annotated[float, Field(ge=0)]; section: Union[Section, str]; material: Union[Material, str]
class Deck(Strict): width: Pos; thickness: Pos; material: Union[Material, str]; weight_in_girder_section: Annotated[bool, Field(description='true: the slab is part of the girder section. false: its weight is added as a load on the girders')]
class Diaphragm(Strict): at: Annotated[list[float], Field(min_length=1, description='Places in the span, 0 to 1, such as [0, 0.5, 1]')]; section: Union[Section, str]; material: Union[Material, str]
class Bridge(Strict):
    version: Literal['1.0']; name: Annotated[str, Field(min_length=1, max_length=12, pattern=r'^[\w -]+$', description='Starts the name of every group')]; kind: Annotated[Literal['beam', 'grillage', 'box', 'slab'], Field(description='beam: one line. grillage: girders with deck strips. box: one spine with arms to the bearings. slab: plates')]
    spans: Annotated[list[Pos], Field(min_length=1, max_length=40, description='m, between bearing lines')]; divisions: Annotated[int, Field(ge=2, le=100, description='Elements per span')]
    continuous: Annotated[bool, Field(description='true: one deck over all supports')]; gap: Annotated[Optional[float], Field(gt=0, le=5, description='Between the bearing lines of two simple spans, m')] = None
    skew: Annotated[float, Field(ge=-60, le=60, description='Degrees between the support line and the normal of the axis; + moves the left side forward')] = 0; alignment: Optional[Alignment] = None; bearings: Bearing
    girders: Optional[Girders] = None; deck: Optional[Deck] = None; diaphragms: Optional[Diaphragm] = None; section: Annotated[Optional[Union[Section, str]], Field(description='beam and box')] = None; material: Optional[Union[Material, str]] = None
    bearing_offsets: Annotated[Optional[list[float]], Field(min_length=1, description='box and slab: distance of each bearing from the axis, + left')] = None; soffit: Annotated[Optional[float], Field(gt=0, description='box: from the node line down to the top of the bearings')] = None; across: Annotated[Optional[int], Field(ge=1, le=200, description='slab: number of plates across')] = None; psc_other_layout: PscOther = False
    @model_validator(mode='after')
    def ok(self):
        need = {'beam': ('section', 'material'), 'box': ('section', 'material', 'bearing_offsets', 'soffit'), 'grillage': ('girders', 'deck'), 'slab': ('deck', 'bearing_offsets', 'across')}[self.kind]; miss = [k for k in need if getattr(self, k) is None]; more = [k for k in ('section', 'material', 'girders', 'deck', 'diaphragms', 'bearing_offsets', 'soffit', 'across') if getattr(self, k) is not None and k not in need+(('diaphragms',) if self.kind == 'grillage' else ())]
        if self.kind == 'grillage' and self.girders and psc_i(self.girders.section) and not self.psc_other_layout: raise ValueError(PSC_WAY)
        if miss: raise ValueError('missing for kind %s: %s' % (self.kind, ', '.join(miss)))
        if more: raise ValueError('not used for kind %s: %s' % (self.kind, ', '.join(more)))
        if not self.continuous and len(self.spans) > 1 and self.gap is None: raise ValueError('simple spans need gap')
        if self.girders and self.girders.number > 1 and self.girders.spacing <= 0: raise ValueError('girders need a spacing')
        if self.girders and (self.girders.number-1)*self.girders.spacing > self.deck.width: raise ValueError('the girders stand outside the deck')
        if self.bearing_offsets and (len(set(self.bearing_offsets)) < len(self.bearing_offsets) or self.kind == 'slab' and max(map(abs, self.bearing_offsets)) > self.deck.width/2): raise ValueError('bearing_offsets are double or outside the deck')
        if self.alignment and abs(sum(q.length for q in self.alignment.parts))+1e-6 < sum(self.spans)+(self.gap or 0)*(len(self.spans)-1)*(not self.continuous): raise ValueError('the alignment is shorter than the bridge')
        return self
def bridge(p, q):
    p.unit(); L = Line(q.alignment, sum(q.spans)+(q.gap or 0)*len(q.spans)); B = Build(p); tan = math.tan(math.radians(q.skew)); units, s = [], 0.0                # a unit is one deck without joint
    if q.continuous:
        S = [0.0]
        for x in q.spans: S.append(S[-1]+x)
        units = [S]
    else:
        for x in q.spans: units.append([s, s+x]); s += x+(q.gap or 0)
    nm = q.name+' '; f = lambda s, y=0, up=0: L.point(s+y*tan, y, up); brg = []; info = p.info
    if q.kind in ('beam', 'box'):
        m = mat(p, q.material); k, h = sec(p, q.section)
        for S in units:
            st = stations(S, q.divisions); N = [B.node(f(x)) for x in st]
            for a, b in zip(N, N[1:]): B.line(a, b, m, k, nm+'Deck')
            for i, x in enumerate(S):
                n = N[st.index(x)]
                if q.kind == 'beam': role = 'fixed' if i == 0 else 'long'; low = beam_support(p, B, n, f(x), q.bearings, role, L.heading(x)); brg.append((x, 0, n, low)); continue
                R = roles(len(S), len(q.bearing_offsets)); T = []
                for j, y in enumerate(q.bearing_offsets): P = f(x, y, -q.soffit); t = B.node(P); T.append(t); brg.append((x, y, t, bearing(p, B, t, P, q.bearings, R(i, j), L.heading(x), nm+'Bearings')))
                p.group('BNGR', nm+'Rigid'); p.item('RIGD', n, {'GROUP_NAME': nm+'Rigid', 'DOF': 111111, 'S_NODE': T}); B.put(nm+'Deck', T)
                if len(T) == 1: p.warn.append('One bearing per support does not hold the box against turning.')
    if q.kind == 'grillage':
        if isinstance(q.girders.section, str) and not q.psc_other_layout:
            x = next((v for v in p.now('SECT').values() if v.get('SECT_NAME') == q.girders.section), {})
            if x.get('SECTTYPE') == 'PSC' or x.get('SECTTYPE') in ('COMPOSITE', 'TAPERED') and (x.get('SECT_BEFORE') or {}).get('SHAPE') in ('CI', 'CPCI', 'PC', 'PSCI'): raise MidasError(PSC_WAY)
        g = q.girders; cast = (CompositeConcrete, CompositeI, CompositeTub, TaperedComposite, TaperedTub); own = not q.deck.weight_in_girder_section
        if own and isinstance(g.section, TaperedTub): g = g.model_copy(update={'section': g.section.model_copy(update={x: getattr(g.section, x).model_copy(update={'weigh_slab': False}) for x in ('start', 'end')})})
        elif own and isinstance(g.section, cast): g = g.model_copy(update={'section': g.section.model_copy(update={'weigh_slab': False})})              # else MIDAS and the load case both weigh the slab
        m = mat(p, g.material); k, h = sec(p, g.section)
        if own and (p.now('SECT')[str(k)].get('SECT_BEFORE') or {}).get('MATL_DENS'): raise MidasError('The composite section "%s" in the model weighs its slab itself (density ratio %g). Set the ratio to 0, or use weight_in_girder_section=true; else the slab counts twice.' % (g.section if isinstance(g.section, str) else g.section.name, p.now('SECT')[str(k)]['SECT_BEFORE']['MATL_DENS']))
        Y = [(j-(g.number-1)/2)*g.spacing for j in range(g.number)]; md = mat(p, q.deck.material); base = p.now('MATL')[str(md)]; par = base['PARAM'][0]; light = nm+'deck strip'
        if par.get('P_TYPE') != 2: E = par['ELAST']; par = {'P_TYPE': 2, 'ELAST': E, 'POISN': .2, 'THERMAL': 1.2e-5}
        mw = same(p, 'MATL', 'NAME', light, dict(base, NAME=light, TYPE='USER', PARAM=[dict(par, DEN=0, MASS=0)])); over = q.deck.width/2-Y[-1]; W = {}; dl = nm+'Slab'
        if q.deck.weight_in_girder_section:
            if h is None or not getattr(g.section, 'slab_width', None): raise MidasError('weight_in_girder_section is true, but the girder section has no slab_width and slab_thickness.')
            t = sum([g.section.slab_width]*g.number); info['slab_width_in_sections'] = {'sum of the girders': round(t, 6), 'deck': q.deck.width}
            if abs(t-q.deck.width) > .01*q.deck.width: p.warn.append('The slab widths in the girder sections add up to %.3f m, but the deck is %.3f m wide: slab weight is not right.' % (t, q.deck.width))
        if q.diaphragms:
            if any(not 0 <= a <= 1 for a in q.diaphragms.at): raise MidasError('Diaphragm places must be between 0 and 1.')
            mq = mat(p, q.diaphragms.material); kq, _ = sec(p, q.diaphragms.section)
        for S in units:
            st = stations(S, q.divisions, q.diaphragms.at if q.diaphragms else ()); N = [[B.node(f(x, y)) for x in st] for y in Y]
            for j in range(g.number):
                for a, b in zip(N[j], N[j][1:]):
                    e = B.line(a, b, m, k, nm+'G%d' % (j+1))
                    if not q.deck.weight_in_girder_section:
                        w = (g.spacing if 0 < j < g.number-1 else g.spacing/2+over) if g.number > 1 else q.deck.width; W[e] = -w*q.deck.thickness*weight_of(p, md)
            half = [((st[i+1] if i+1 < len(st) else st[i])-(st[i-1] if i else st[i]))/2 for i in range(len(st))]
            for i, x in enumerate(st):
                kd = section(p, Rect(shape='rectangle', name=nm+'strip %g' % round(half[i]*1000), depth=q.deck.thickness, width=round(half[i], 3)))[0] if g.number > 1 else None
                if g.number > 1 and over > .05: r = B.node(f(x, -q.deck.width/2)); B.line(r, N[0][i], mw, kd, nm+'Strips')          # the strips reach the deck edges: MIDAS stops when a wheel stands beyond them
                for j in range(g.number-1): B.line(N[j][i], N[j+1][i], mw, kd, nm+'Strips')
                if g.number > 1 and over > .05: B.line(N[-1][i], B.node(f(x, q.deck.width/2)), mw, kd, nm+'Strips')
            info['sections_by_hand'] = {a: v for a, v in info.get('sections_by_hand', {}).items() if ' strip ' not in a}
            if q.diaphragms:
                for x in sorted({round(a+u*(c-a), 6) for a, c in zip(S, S[1:]) for u in q.diaphragms.at}):
                    i = min(range(len(st)), key=lambda i: abs(st[i]-x))
                    for j in range(g.number-1): B.line(N[j][i], N[j+1][i], mq, kq, nm+'Diaphragms')
            R = roles(len(S), g.number)
            for i, x in enumerate(S):
                for j, y in enumerate(Y): n = N[j][st.index(x)]; brg.append((x, y, n, bearing(p, B, n, f(x, y), q.bearings, R(i, j), L.heading(x+y*tan), nm+'Bearings')))
            if g.number == 1: p.warn.append('One girder on one bearing line is not held against turning.')
        if W:
            c = p.case(dl[:20], 'DC', 'Deck slab weight'); p.group('LDGR', c)
            for e, w in W.items(): line_load(p, e, c, w, at=0)
            info['slab_load_total_kN'] = round(sum(w*length(p, e) for e, w in W.items()), 3); p.notes.append('The deck slab weight is in the load case "%s"; the deck strips have no weight.' % c)
        if not q.deck.weight_in_girder_section and not isinstance(g.section, (str, CompositeConcrete, CompositeI, CompositeTub, TaperedComposite, TaperedTub)): p.warn.append('The girder section is without the deck slab, so the model is too soft and the girder forces and deflections are those of the bare girder. RCC T-beam cast in one piece: give slab_width and slab_thickness in the i_girder section and weight_in_girder_section=true. Precast girder with slab cast later: use concrete_composite.')
        if q.diaphragms: p.notes.append('Diaphragms lie on the same nodes as the deck strips there; both stiffnesses act together. midas_preflight shows these pairs as a warning; that is meant here.')
    if q.kind == 'slab':
        d = q.deck; m = mat(p, d.material); t = thick(p, d.thickness); Y = sorted({round(-d.width/2+d.width*i/q.across, 6) for i in range(q.across+1)}); Y = snap(Y, q.bearing_offsets)
        for S in units:
            st = stations(S, q.divisions); N = [[B.node(f(x, y)) for x in st] for y in Y]
            for j in range(len(Y)-1):
                for i in range(len(st)-1): B.plate([N[j][i], N[j][i+1], N[j+1][i+1], N[j+1][i]], m, t, nm+'Deck')
            R = roles(len(S), len(q.bearing_offsets))
            for i, x in enumerate(S):
                for j, y in enumerate(q.bearing_offsets): n = N[Y.index(round(y, 6))][st.index(x)]; brg.append((x, y, n, bearing(p, B, n, f(x, y), q.bearings, R(i, j), L.heading(x+y*tan), nm+'Bearings')))
    B.done(); info['bearings'] = [{'station': round(x, 3), 'offset': round(y, 3), 'node': n, 'support_node': b} for x, y, n, b in brg][:60]
    c = p.case((nm+'Self weight')[:20], 'DC', 'Self weight')
    if p.have('BODF'): p.warn.append('The model has self weight already (%s); none was added.' % ', '.join(str(r.get('LCNAME')) for r in p.have('BODF').values()))
    else: p.add('BODF', {'LCNAME': c, 'GROUP_NAME': '', 'FV': [0, 0, -1]})
    if q.alignment and any(x.kind == 'arc' for x in q.alignment.parts): p.notes.append('Curved parts are made of straight elements; the largest distance to the arc is %.4f m.' % max((sum(q.spans)/len(q.spans)/q.divisions)**2/8/x.radius for x in q.alignment.parts if x.kind == 'arc'))
    if q.kind == 'grillage' and abs(q.skew) > 20: p.notes.append('The deck strips run along the skew. For skew above about 20 degrees strips at right angles to the girders are often preferred; the user must decide.')
    p.notes.append('Node line = centre line of the sections. Sections without offset; girder and slab are not at different heights in this model.'); return B
def weight_of(p, m):
    d = p.now('MATL')[str(m)]['PARAM'][0]
    if d.get('DEN') is None: raise MidasError('The weight of the deck material is not known (material of the MIDAS database). Use a material with own values for the deck, or put the slab into the girder section.')
    return d['DEN']
def beam_support(p, B, n, P, b, role, h):
    low = bearing(p, B, n, P, b, role, h)
    if low is None:                                                          # one line needs a hold against turning about itself
        r = p.new['CONS'][str(n)]['ITEMS'][-1]; r['CONSTRAINT'] = r['CONSTRAINT'][:3]+'1000'
        if abs(math.sin(math.radians(h))) > 1e-6: p.warn.append('The beam is not along global X; its plain supports are in global directions.')
    else: p.new['ELNK'][str(p.next('ELNK')-1)]['SDR'][5] = 1e7; p.new['ELNK'][str(p.next('ELNK')-1)]['SDR'][3] = 1e3
    return low
def stations(S, n, more=()):
    o = [S[0]]
    for a, b in zip(S, S[1:]): o += [round(a+(b-a)*u, 6) for u in sorted({round(i/n, 9) for i in range(n+1)} | {round(float(u), 9) for u in more}) if u > 0]
    o[0] = round(o[0], 6); S[:] = [round(x, 6) for x in S]; return list(dict.fromkeys(o))
def snap(Y, want):
    """Moves the nearest mesh line to every bearing, or adds a line"""
    Y = list(Y); w = min(b-a for a, b in zip(Y, Y[1:]))
    for y in want:
        i = min(range(len(Y)), key=lambda i: abs(Y[i]-y))
        if abs(Y[i]-y) < .35*w and 0 < i < len(Y)-1 and Y[i] not in [round(x, 6) for x in want]: Y[i] = round(y, 6)
        elif abs(Y[i]-y) > 1e-6: Y.append(round(y, 6)); Y.sort()
    return Y
def length(p, e): r = p.now('ELEM')[str(e)]; N = p.now('NODE'); a, b = [np.array([N[str(n)][c] for c in 'XYZ']) for n in r['NODE'][:2]]; return float(np.linalg.norm(b-a))
def line_load(p, e, case, w, direction='GZ', typ='UNILOAD', D=None, P=None, group=None, at=None):
    """Beam load. at = distance from the offset point of the section (the node line; deck top when the section hangs below it): m up for a horizontal load, m along local y for a vertical one.
    With at the load refers to the offset point (ECCEN_TYPE 1), never to the centroid. Without at MIDAS puts the load at the centroid."""
    r = {'LCNAME': case, 'GROUP_NAME': group if group is not None else case, 'CMD': 'BEAM', 'TYPE': typ, 'DIRECTION': direction, 'USE_PROJECTION': False, 'USE_ECCEN': at is not None, 'D': D or [0, 1, 0, 0], 'P': P or [round(w, 6), round(w, 6), 0, 0]}
    if at is not None: r.update(ECCEN_TYPE=1, ECCEN_DIR='LY' if direction == 'GZ' else 'GZ', I_END=round(float(at), 6)+0.0, J_END=round(float(at), 6)+0.0, USE_J_END=False)
    p.item('BMLD', e, r)
