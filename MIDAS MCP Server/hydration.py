"""Heat of hydration of mass concrete (pile cap, raft, thick pier) poured in lifts: solid elements for MIDAS, and an own one-dimensional calculation to compare with.
The order of the MIDAS data follows the mat foundation example of the MIT library midas_civil of MIDASIT; the code here is new. Units kN, m, kJ, hours, C."""
import math
from typing import Annotated, Optional, Union
import numpy as np
from pydantic import Field, model_validator
import bridge as b
from core import Strict
from midas_client import MidasError
Pos = b.Pos; G = 9.806
class Heat(Strict): specific_heat: Annotated[float, Field(gt=.3, lt=3, description='kJ/(kg C); concrete about 1.0 to 1.15')]; conductivity: Annotated[float, Field(gt=.1, lt=10, description='W/(m C); concrete about 1.6 to 3')]
class Lift(Strict): height: Pos; elements: Annotated[int, Field(ge=1, le=40, description='Elements over the height')]; hours: Annotated[list[Pos], Field(min_length=1, max_length=60, description='Time points after pouring this lift, counted from 0; the last one is when the next lift is poured')]
class Soil(Strict): depth: Pos; margin: Annotated[float, Field(gt=0, description='Beyond the edge of the concrete, m')]; elements: Annotated[int, Field(ge=1, le=20, description='Over the depth')]; material: Union[b.Material, str]; heat: Heat; temperature: float
class Mass(Strict):
    name: Annotated[str, Field(min_length=1, max_length=8, pattern=r'^[\w -]+$')]; length: Pos; width: Pos; lifts: Annotated[list[Lift], Field(min_length=1, max_length=10)]; mesh: Annotated[float, Field(gt=0, le=3, description='Element size in plan, m')]
    material: Union[b.Material, str]; heat: Heat; soil: Annotated[Optional[Soil], Field(description='Ground or older concrete under the block. Empty = nothing below, base held only upwards and without heat flow')] = None
    adiabatic_rise: Annotated[Optional[float], Field(gt=0, lt=100, description='K in C: largest temperature rise without loss of heat')] = None; cement: Annotated[Optional[float], Field(gt=0, lt=800, description='kg/m3, together with heat_of_cement instead of adiabatic_rise')] = None; heat_of_cement: Annotated[Optional[float], Field(gt=0, lt=600, description='kJ/kg, final value')] = None
    rate: Annotated[float, Field(gt=0, le=5, description='a in K(1 - exp(-a t)), t in days')]; placing_temperature: Annotated[float, Field(ge=0, le=45)]; air_temperature: Annotated[float, Field(ge=-30, le=55)]
    convection_top: Annotated[float, Field(gt=0, le=60, description='W/(m2 C): about 8 plywood or wet covering, 14 steel form or open')]; convection_sides: Annotated[float, Field(gt=0, le=60)]; quarter: Annotated[bool, Field(description='true: only a quarter with two planes of symmetry')] = True
    creep_and_shrinkage: Annotated[bool, Field(description='Needs midas_time_dependent for the concrete material first')] = False; difference_limit: Annotated[Optional[float], Field(gt=0, description='Allowed difference core to surface from the specification, C')] = None; peak_limit: Annotated[Optional[float], Field(gt=0, description='Allowed highest temperature, C')] = None
    @model_validator(mode='after')
    def ok(self):
        if (self.adiabatic_rise is None) == (self.cement is None or self.heat_of_cement is None) or (self.cement is None) != (self.heat_of_cement is None): raise ValueError('give either adiabatic_rise, or cement and heat_of_cement')
        if any(any(y <= x for x, y in zip(l.hours, l.hours[1:])) for l in self.lifts): raise ValueError('hours must rise')
        return self
def rise(q, density): return q.adiabatic_rise or q.cement*q.heat_of_cement/(density/G*1000*q.heat.specific_heat)
def one_line(q, density, K, soil_density):
    """Temperatures on a vertical line in the middle: heat goes only up and down, so the core comes out a little hot (safe side). Explicit steps, layers of about 5 cm"""
    S = q.soil; tops = np.cumsum([l.height for l in q.lifts]); H = float(tops[-1]); z0 = -S.depth if S else 0; n = max(20, min(400, round((H-z0)/.05))); dz = (H-z0)/n; z = z0+dz*(np.arange(n)+.5); con = z > 0; kc, cc = q.heat.conductivity*3.6, density/G*1000*q.heat.specific_heat
    k = np.where(con, kc, S.heat.conductivity*3.6 if S else kc); c = np.where(con, cc, soil_density/G*1000*S.heat.specific_heat if S else cc); T = np.where(con, q.placing_temperature, S.temperature if S else q.placing_temperature); born = np.zeros(n); t = 0.; tops = [float(x) for x in tops]; peak = (0, 0, 0); diff = (0, 0); out = []
    for i, l in enumerate(q.lifts):
        top = tops[i]; m = max(1, int(round((top-z0)/dz))); born[(z > top-l.height) & (z <= top)] = t; end = t+l.hours[-1]; dt0 = float(min(.35*(dz*dz*c/k).min(), .25*dz*cc/(q.convection_top*3.6), 1.)); km = 2*k[:m-1]*k[1:m]/(k[:m-1]+k[1:m]); h = 1/(1/(q.convection_top*3.6)+dz/2/kc)
        while t < end-1e-9:
            dt = min(dt0, end-t); f = km*(T[1:m]-T[:m-1])/dz; d = np.zeros(m); d[:-1] += f; d[1:] -= f; d[-1] -= h*(T[m-1]-q.air_temperature)
            if S: d[0] += k[0]*(S.temperature-T[0])/(dz/2)
            a = q.rate/24; g = np.where(con[:m], cc*K*(np.exp(-a*(t-born[:m]))-np.exp(-a*(t+dt-born[:m])))/dt, 0); T[:m] += dt*(d/dz+g)/c[:m]; t += dt; C = T[:m][con[:m]]; j = int(C.argmax()); face = q.air_temperature+(T[m-1]-q.air_temperature)*h/(q.convection_top*3.6)
            if C[j] > peak[0]: peak = (float(C[j]), float(t), float(z[:m][con[:m]][j]))
            if C[j]-face > diff[0]: diff = (float(C[j]-face), float(t))
        out.append({'lift': i+1, 'end_hour': round(float(t), 1), 'core_C': round(float(C.max()), 1), 'top_face_C': round(float(face), 1)})
    return {'highest_C': round(peak[0], 1), 'at_hour': round(peak[1], 1), 'height_above_base_m': round(peak[2], 2), 'largest_difference_core_to_top_face_C': round(diff[0], 1), 'difference_at_hour': round(diff[1], 1), 'end_of_lifts': out}
def weight(p, k, given=None):
    d = p.now('MATL')[str(k)]['PARAM'][0].get('DEN') if given is None else given
    if not d: raise MidasError('The weight of the material is not known (material of the MIDAS database). Use a material with own values.')
    return d
def make(p, q):
    p.unit(); u = next(iter(p.old['UNIT'].values()), {})
    if str(u.get('HEAT', 'KJ')).upper() != 'KJ' or str(u.get('TEMPER', 'C')).upper() != 'C': raise MidasError('The heat unit of the model must be kJ and C.')
    nm = q.name+' '; m = b.mat(p, q.material); den = weight(p, m); K = rise(q, den); S = q.soil; ms = b.mat(p, S.material) if S else None; ds = weight(p, ms) if S else None
    if m == ms: raise MidasError('Concrete and ground need different materials (own names).')
    if q.creep_and_shrinkage and str(m) not in p.have('TMAT'): raise MidasError('creep_and_shrinkage needs the time dependent link of the concrete: call midas_time_dependent first.')
    def heat(k, h, w):
        old = p.now('MATL')[str(k)]; new = dict(old, HE_SPEC=round(h.specific_heat*1000/G, 4), HE_COND=round(h.conductivity*3.6, 4)); p.new.setdefault('MATL', {})[str(k)] = new
    heat(m, q.heat, den); S and heat(ms, S.heat, ds); f = .5 if q.quarter else 1; Lx, Ly = q.length*f, q.width*f; grid = lambda L, e: [round(L*i/max(1, math.ceil(L/q.mesh-1e-9)), 6) for i in range(max(1, math.ceil(L/q.mesh-1e-9))+1)]
    def line(L):
        g = grid(L, 0)
        if not S: return g, 0
        o = [round(L+x, 6) for x in grid(S.margin, 0)[1:]]; return ([] if q.quarter else [round(-x, 6) for x in reversed(grid(S.margin, 0)[1:])])+g+o, 0 if q.quarter else len(o)
    X, x0 = line(Lx); Y, y0 = line(Ly); nx, ny = len(grid(Lx, 0))-1, len(grid(Ly, 0))-1; Z = [round(-S.depth+S.depth*i/S.elements, 6) for i in range(S.elements)] if S else []; ks = len(Z); Z.append(0.0); own = [-1]*ks
    for i, l in enumerate(q.lifts): z = Z[-1]; Z += [round(z+l.height*(j+1)/l.elements, 6) for j in range(l.elements)]; own += [i]*l.elements
    count = sum((len(X)-1)*(len(Y)-1) if o < 0 else nx*ny for o in own)
    if count > 15000: raise MidasError('%d solid elements would be made; the limit here is 15000. Use a larger mesh.' % count)
    B = b.Build(p); N = {}; ST = lambda i: nm+('Ground' if i < 0 else 'Lift %d' % (i+1)); el = []; first = {}
    def node(i, j, k, o):
        if (i, j, k) not in N: N[i, j, k] = B.node((X[i], Y[j], Z[k])); first[i, j, k] = o
        return N[i, j, k]
    for k, o in enumerate(own):
        I, J = (range(len(X)-1), range(len(Y)-1)) if o < 0 else (range(x0, x0+nx), range(y0, y0+ny))
        for j in J:
            for i in I:
                n = [node(a, c, d, o) for d in (k, k+1) for a, c in ((i, j), (i+1, j), (i+1, j+1), (i, j+1))]; e = B.e; p.add('ELEM', {'TYPE': 'SOLID', 'MATL': ms if o < 0 else m, 'SECT': 0, 'NODE': n}, e); B.e += 1; B.put(ST(o), n, [e]); el.append((e, i, j, k, o))
    B.done(); sup = lambda o: ST(o)+' held'; F = nm+'Air'; C1, C2 = nm+'Top', nm+'Sides'; p.add('ETFC', {'NAME': F, 'TYPE': 'CONST', 'TEMP': q.air_temperature})
    for n, v in ((C1, q.convection_top), (C2, q.convection_sides)): p.add('CCFC', {'NAME': n, 'TYPE': 'CONST', 'COEF': round(v*3.6, 4)})
    p.add('HSFC', {'NAME': nm+'Heat', 'TYPE': 'FUNC', 'OPT_USE_CONC_DATA': False, 'K': round(K, 3), 'ALPHA': q.rate}); groups = {}
    def hold(o, n, c): g = sup(o); groups.setdefault(o, set()).add(g); b.support(p, n, c, g)
    last = len(X)-1, len(Y)-1
    for (i, j, k), n in N.items():
        o = first[i, j, k]; c = [0, 0, 0]
        if S and k == 0: c = [1, 1, 1]
        elif not S and k == 0: c[2] = 1
        if q.quarter and i == 0 or S and o < 0 and i in (0, last[0]): c[0] = 1
        if q.quarter and j == 0 or S and o < 0 and j in (0, last[1]): c[1] = 1
        if not S and not q.quarter and k == 0 and j == 0 and i in (0, last[0]): c[1] = 1; c[0] = int(i == 0)
        if any(c): hold(o, n, ''.join(map(str, c))+'0000')
        if S and (k == 0): g = sup(-1); p.item('HSPT', n, {'GROUP_NAME': g, 'TEMPER': S.temperature})
    air = lambda o, what: groups.setdefault(o, set()).add(ST(o)+what) or p.group('BNGR', ST(o)+what)
    def face(e, no, cc, o, what): air(o, what); p.item('HECB', e, {'GROUP_NAME': ST(o)+what, 'FACE_NO': no, 'CCFC_NAME': cc, 'ETFC_NAME': F})
    ends = {i: max(k for k, o in enumerate(own) if o == i) for i in range(len(q.lifts))}
    for e, i, j, k, o in el:
        if o >= 0:
            p.add('HAHS', {'FUNC_NAME': nm+'Heat'}, e)
            if k == ends[o]: face(e, 2, C1, o, ' top')
            if j == y0 and not q.quarter: face(e, 3, C2, o, ' sides')
            if i == x0+nx-1: face(e, 4, C2, o, ' sides')
            if j == y0+ny-1: face(e, 5, C2, o, ' sides')
            if i == x0 and not q.quarter: face(e, 6, C2, o, ' sides')
        elif k == ks-1 and not (x0 <= i < x0+nx and y0 <= j < y0+ny): face(e, 2, C1, -1, ' top')
    if p.have('HSTG') or p.have('HHCT'): raise MidasError('The model has data for heat of hydration already. Use a new model.')
    for i, l in enumerate(q.lifts):
        act = [ST(i)]+([ST(-1)] if S and i == 0 else []); bn = sorted(groups.get(i, set()) | (groups.get(-1, set()) if S and i == 0 else set()))
        p.add('HSTG', {'NAME': ST(i), 'bINITAL_TEMP': True, 'INITIAL_TEMP': q.placing_temperature, 'ADD_STEP': l.hours, 'ACT_ELEM': act, 'ACT_BNGR': bn, 'DACT_BNGR': [ST(i-1)+' top'] if i else [], 'ACT_LOAD': [], 'DACT_LOAD': []})
    H = {'FINAL_STAGE': True, 'STAGE_NAME': '', 'THETA': 1, 'INIT_TEMP': q.placing_temperature, 'EVAL': 'GAUSS', 'OPT_USE_EQUI_AGE': q.creep_and_shrinkage, 'OPT_INCL_SELF_WEIGHT': False, 'SELF_WEIGHT_FACTOR': -1, 'OPT_IS_CREEP_SHRINKAGE': q.creep_and_shrinkage}
    if q.creep_and_shrinkage: H['ITEM'] = {'TYPE': 'BOTH', 'CREEP_CALC_METHOD': 0, 'M_GENERAL': {'ITER': 20, 'TOL': .001}}
    p.add('HHCT', H); o = one_line(q, den, K, ds); p.info['adiabatic_rise_C'] = round(K, 1); p.info['highest_possible_C'] = round(K+q.placing_temperature, 1); p.info['own_calculation_on_a_vertical_line'] = o; p.info['solid_elements'] = count
    for v, l, t in ((o['highest_C'], q.peak_limit, 'highest temperature'), (o['largest_difference_core_to_top_face_C'], q.difference_limit, 'difference core to surface')):
        if l and v > l: p.warn.append('Own calculation: %s %.1f C is above the limit %.1f C.' % (t, v, l))
    if S and abs(S.temperature-q.placing_temperature) > .1: p.warn.append('MIDAS starts all parts of the first stage, also the ground, at the placing temperature %.1f C; only the bottom of the ground is held at %.1f C. The own calculation starts the ground at its own temperature.' % (q.placing_temperature, S.temperature))
    p.warn.append('Specific heat goes to MIDAS per weight, kJ/(kN C), conductivity in kJ/(m h C). This was not proven on a real Civil NX yet: compare the highest temperature of MIDAS with the own calculation before using stresses.')
    p.notes += ['Heat K(1 - exp(-a t)) with K = %.1f C, a = %g per day.' % (K, q.rate), 'Use a new model only for this. After the analysis: midas_results with HEAT_HYDR_TEMPERATURE and HEAT_HYDR_STRESS_G.', 'Without creep the stresses come out too high.' if not q.creep_and_shrinkage else 'Creep and shrinkage are taken from the time dependent material.', 'The tensile strength against time and the crack check need the strength function of the material (midas_time_dependent).']
