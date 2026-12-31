"""Strength of any reinforced or prestressed concrete section under axial force and bending about both axes, IRC:112-2020 (cl. 6.4.2.8, 8.2.1, 11.2.1, 12.2, 16.2.2).
The idea (any shape, interaction curve, moment-curvature) comes from the MIT library concreteproperties of Robbie van Leeuwen; the code here is new. MPa and mm inside.
Signs: compression +, M_y + when the top is pressed, M_z + when the side of positive y is pressed."""
import math
from typing import Annotated, Literal, Optional, Union
import numpy as np
from pydantic import Field
import bridge
from core import Strict
from midas_client import MidasError
EC2, ECU, ES, EP = .002, .0035, 2e5, 1.95e5; Pos = Annotated[float, Field(gt=0)]
Dia = Annotated[float, Field(ge=6, le=50, description='mm')]; Two = Annotated[list[float], Field(min_length=2, max_length=2, description='[y, z] in m')]
class Bar(Strict): kind: Literal['bars']; diameter: Dia; places: Annotated[list[Two], Field(min_length=1)]
class Row(Strict): kind: Literal['row']; diameter: Dia; number: Annotated[int, Field(ge=1, le=200)]; first: Two; last: Two
class Ring(Strict): kind: Literal['ring']; diameter: Dia; number: Annotated[int, Field(ge=4, le=200)]; ring_diameter: Annotated[float, Field(gt=0, description='Through the bar centres, m')]
class Strand(Strict): kind: Literal['tendons']; area: Annotated[float, Field(gt=0, description='mm2 of one tendon')]; places: Annotated[list[Two], Field(min_length=1)]; strength: Annotated[float, Field(ge=1000, le=2200, description='fpk, MPa')]; stress_after_losses: Annotated[float, Field(ge=0, le=1700, description='MPa')]
Steel = Annotated[Union[Bar, Row, Ring, Strand], Field(discriminator='kind')]
class Load(Strict):
    name: str = ''; N: Annotated[float, Field(description='kN, compression +')]; M_y: Annotated[float, Field(description='kNm, + when the top is pressed')] = 0; M_z: Annotated[float, Field(description='kNm, + when the side of positive y is pressed')] = 0
class Service(Load): kind: Literal['rare', 'quasi_permanent']
class Slender(Strict): effective_length_y: Annotated[float, Field(gt=0, description='m, for bending M_y')]; effective_length_z: Pos; effective_creep: Annotated[float, Field(ge=0, le=5, description='phi_ef of cl. 11.2.1')]; moment_ratio: Annotated[float, Field(ge=-1, le=1, description='M01/M02 of the first order end moments; 1 is safe')] = 1

class Sec:
    def __init__(s, shape, fck, fyk, steel):
        s.fcd = .67*fck/1.5; s.fyd = fyk/1.15; s.round = isinstance(shape, (bridge.Circle, bridge.Pipe))
        if isinstance(shape, (bridge.SteelI, bridge.CompositeI)): raise MidasError('Only concrete shapes.')
        if isinstance(shape, bridge.Rect): b, h = shape.width/2, shape.depth; R, H = [(-b, -h), (b, -h), (b, 0), (-b, 0)], []
        elif s.round:
            d = shape.diameter; n = 180; k = math.sqrt(2*math.pi/n/math.sin(2*math.pi/n)); c = lambda r: [(k*r*math.cos(2*math.pi*i/n), -d/2+k*r*math.sin(2*math.pi*i/n)) for i in range(n)]      # same area as the circle
            R = c(d/2); i = d/2-getattr(shape, 'thickness', d); H = [c(i)] if i > 1e-9 else []
        else: R, H, _ = bridge.shape(shape)
        g = bridge.props([R], H); s.A = g['A']*1e6; s.Iy, s.Iz = g['Iyy']*1e12, g['Izz']*1e12; s.c = np.array([g['y'], g['z']])*1e3; s.P = P = [np.array(r, float)*1e3-s.c for r in [R]+H]
        s.a = np.concatenate(P); s.b = np.concatenate([np.roll(r, -1, 0) for r in P]); B = []
        for q in steel:
            if q.kind == 'row': L = np.linspace(q.first, q.last, q.number).tolist()
            elif q.kind == 'ring':
                if not s.round: raise MidasError('A ring of bars needs a round section.')
                L = [(q.ring_diameter/2*math.sin(2*math.pi*i/q.number), g['z']+q.ring_diameter/2*math.cos(2*math.pi*i/q.number)) for i in range(q.number)]
            else: L = q.places
            t = q.kind == 'tendons'; ar = q.area if t else math.pi*q.diameter**2/4; B += [(p[0]*1e3-s.c[0], p[1]*1e3-s.c[1], ar, .87*q.strength/1.15 if t else s.fyd, q.stress_after_losses/EP if t else 0, EP if t else ES, 0 if t else q.diameter) for p in L]
        s.B = np.array(B, float); out = [i+1 for i, p in enumerate(s.B) if not s.inside(p[:2])]
        if out: raise MidasError('Steel outside the concrete: number %s. Places are [y, z] in m; for all shapes except a polygon y = 0 is the middle and z = 0 the top, down is negative.' % ', '.join(map(str, out[:8])))
        s.As = s.B[s.B[:, 6] > 0, 2].sum()
    def inside(s, p):
        c = False
        for (y1, z1), (y2, z2) in zip(s.a, s.b):
            if (z1 > p[1]) != (z2 > p[1]) and p[0] < (y2-y1)*(p[1]-z1)/(z2-z1)+y1: c = not c
        return c
    def strips(s, t, n=300):
        """Strips at right angles to direction t (angle from +z towards +y): distance v, area, centre u, and both directions"""
        d, e = np.array([math.sin(t), math.cos(t)]), np.array([math.cos(t), -math.sin(t)]); va, vb, ua, ub = s.a@d, s.b@d, s.a@e, s.b@e; k = np.linspace(va.min(), va.max(), n+1); v = (k[1:]+k[:-1])/2; V = v[:, None]
        hit = (va > V) != (vb > V); w = np.where(hit, vb-va, 1); u = np.sort(np.where(hit, ua+(V-va)/w*(ub-ua), np.inf), 1); u = np.where(np.isinf(u), 0, u); m = u.shape[1]//2; lo, hi = u[:, 0:2*m:2], u[:, 1:2*m:2]
        W = (hi-lo).sum(1); return v, W*(k[1]-k[0]), np.divide(((hi**2-lo**2)/2).sum(1), W, out=np.zeros(n), where=W > 0), d, e
    def concrete(s, x): x = np.clip(x, 0, None); return np.where(x < EC2, s.fcd*(1-(1-np.clip(x/EC2, 0, 1))**2), s.fcd)
    def result(s, S, strain):
        """N, M_y, M_z and steel strains for a strain that is a function of the distance v"""
        v, a, u, d, e = S; f = s.concrete(strain(v))*a; p = f@v*d+f@u*e; b = s.B; x = strain(b[:, :2]@d); g = (np.clip(b[:, 5]*(x-b[:, 4]), -b[:, 3], b[:, 3])-s.concrete(x))*b[:, 2]; r = p+g@b[:, :2]; return f.sum()+g.sum(), r[1], r[0], x
    @staticmethod
    def limit(c, h, top):
        """Ultimate strain for a neutral axis at depth c: 3.5 per mille at the edge, or 2 per mille at 3/7 of the depth when all is pressed (cl. 8.2.1)"""
        k = ECU/c if c <= h else EC2/(c-(1-EC2/ECU)*h); return lambda v: k*(c-(top-v))
    def edge(s, S): va = s.a@S[3]; return va.max(), va.max()-va.min()
    def at(s, S, N):
        """Ultimate M_y, M_z, neutral axis depth and steel strains when the axial force is N"""
        top, h = s.edge(S); lo, hi = 1e-4*h, 1e4*h
        for _ in range(60):
            c = math.sqrt(lo*hi)
            if s.result(S, s.limit(c, h, top))[0] < N: lo = c
            else: hi = c
        r = s.result(S, s.limit(c, h, top)); return r[1], r[2], c, r[3]
    def ends(s):
        """Pure compression (strain 2 per mille) and pure tension"""
        S = s.strips(0); return s.result(S, lambda v: np.full(np.shape(v), EC2))[0], s.result(S, lambda v: np.full(np.shape(v), -.05))[0]
    def curve(s, N, n=72): return np.array([s.at(s.strips(2*math.pi*i/n), N)[:2] for i in range(n)])
    def inner(s, C, my, mz):
        """Strength divided by moment along the line from (0, 0) in the direction of the moment to the closed curve C, and the least share of the moment that must be there. A tendon at the bottom without steel at the top can leave (0, 0) outside the curve: then the line enters the curve first and the strength is where it leaves."""
        m = np.array([my, mz]); K = []
        for p, q in zip(C, np.roll(C, -1, 0)):
            M = np.column_stack([m, p-q])
            if abs(np.linalg.det(M)) < 1e-9: continue
            k, t = np.linalg.solve(M, p)
            if k > 0 and -1e-9 <= t <= 1+1e-9 and not any(abs(k-x) < 1e-6*k for x in K): K.append(k)
        K.sort(); return (None, 0) if not K else (K[1], K[0]) if len(K)%2 == 0 else (K[0], 0)
    def cracked(s, N, my, mz, n):
        """Linear stresses without concrete in tension, n = Es/Ec: concrete stress at the corners, steel stress"""
        T = np.array([N, my, mz]); r = np.array([s.A, s.Iy, s.Iz]); b = s.B; h = float(np.ptp(s.a[:, 1])); w = np.array([1, 1/h, 1/h]); x = T/r; F = max(np.abs(T*w).max(), 1); q0 = np.array([1, 1/h, 1/h])
        def R(x):
            v, a, u, d, e = s.strips(math.atan2(x[2], x[1]), 200); g = np.clip(x[0]+math.hypot(x[1], x[2])*v, 0, None)*a; p = g@v*d+g@u*e; q = x[0]+b[:, 1]*x[1]+b[:, 0]*x[2]; f = (n*q-np.clip(q, 0, None))*b[:, 2]; p = p+f@b[:, :2]; return (np.array([g.sum()+f.sum(), p[1], p[0]])-T)*w/F
        e0 = R(x)
        for _ in range(100):
            if np.abs(e0).max() < 1e-7: break
            z = max(abs(x[0]), h*abs(x[1]), h*abs(x[2]), 1e-6); J = np.column_stack([(R(x+v)-e0)/1e-5/z for v in np.diag(q0*1e-5*z)])*1; dx = np.linalg.solve(J, -e0)*q0; k = 1.
            while k > 1e-4:
                e1 = R(x+k*dx)
                if np.abs(e1).max() < np.abs(e0).max(): break
                k /= 2
            else: raise MidasError('The stresses of the cracked section were not found (the tension may be more than the section can hold).')
            x, e0 = x+k*dx, e1
        else: raise MidasError('The stresses of the cracked section were not found.')
        return x[0]+s.a[:, 1]*x[1]+s.a[:, 0]*x[2], n*(x[0]+b[:, 1]*x[1]+b[:, 0]*x[2])
    def bend(s, N, sign, steps=40):
        """(curvature 1/m, moment kNm, largest steel strain per mille) with design strengths, about y"""
        S = s.strips(0 if sign > 0 else math.pi); top, h = s.edge(S); c = s.at(S, N)[2]; k1 = ECU/c if c <= h else EC2/(c-(1-EC2/ECU)*h); o = []
        for i in range(1, steps+1):
            k = k1*(i/steps)**1.5; lo, hi = -.06, .02
            for _ in range(50):
                m = (lo+hi)/2
                if s.result(S, lambda v: m-k*(top-v))[0] < N: lo = m
                else: hi = m
            r = s.result(S, lambda v: m-k*(top-v)); o.append((k*1e3, abs(r[1])/1e6, -r[3][s.B[:, 6] > 0].min(initial=0)*1e3))
        return o

def check(shape, fck, fyk, steel, loads, service=(), creep=None, slender=None, curve_N=None, curvature_N=None):
    s = Sec(shape, fck, fyk, steel); Nc, Nt = s.ends(); o = {'concrete_area_mm2': round(s.A), 'bar_area_mm2': round(s.As), 'steel_percent': round(100*s.As/s.A, 3), 'axial_strength_kN': {'compression': round(Nc/1e3, 1), 'tension': round(-Nt/1e3, 1)}}; bad, note, R, seen = [], [], [], {}
    for i, l in enumerate(loads):
        n = l.name or 'Load %d' % (i+1); N = l.N*1e3; my, mz = l.M_y*1e6, l.M_z*1e6; r = {'forces': n, 'N_kN': l.N, 'M_y_kNm': l.M_y, 'M_z_kNm': l.M_z}; R.append(r); r['ok'] = False
        if not Nt < N < Nc: r['why'] = 'The axial force alone is more than the section carries.'
        else:
            if N not in seen: seen[N] = s.curve(N)
            k, least = s.inner(seen[N], my, mz) if my or mz else (None, 0)
            if my or mz:
                if k is None: r['why'] = 'No strength in this direction at this axial force.'
                else: r.update(strength_same_direction_kNm=round(k*math.hypot(my, mz)/1e6, 1), use=round(1/k, 3), ok=bool(k >= 1 >= least), **({'least_moment_kNm': round(least*math.hypot(my, mz)/1e6, 1), 'why': 'Below this moment the prestress alone breaks the section in the strength limit (no steel on the other side).'} if least > 1 else {}))
            else: r.update(use=round(N/(Nc if N > 0 else Nt), 3), ok=True)
        if not r['ok']: bad.append(n)
    o['ULS'] = R; NE = max([l.N for l in loads]+[0])*1e3; lim = max(.1*NE/s.fyd, .002*s.A)
    if NE > .1*s.fcd*s.A:
        q = o['column_steel_16_2_2'] = {'least_mm2': round(lim), 'most_mm2': round(.04*s.A), 'given_mm2': round(s.As)}; q['ok'] = bool(lim <= s.As <= .04*s.A); bad += [] if q['ok'] else ['steel area, cl. 16.2.2']
    if service:
        if (s.B[:, 6] == 0).any(): raise MidasError('The service check works for sections without tendons. Use psc_design_check for a PSC girder.')
        if creep is None: raise MidasError('The service check needs creep.')
        from rcc import ECM
        o['SLS'] = []
        for i, l in enumerate(service):
            q = l.kind == 'quasi_permanent'; f, g = s.cracked(l.N*1e3, l.M_y*1e6, l.M_z*1e6, ES/(ECM(fck)/(1+creep) if q else ECM(fck))); c = .36*fck if q else .48*fck; r = {'forces': l.name or 'Service %d' % (i+1), 'kind': l.kind, 'concrete_MPa': round(float(max(f.max(), 0)), 2), 'limit_concrete': round(c, 2), 'steel_tension_MPa': round(float(max(-g.min(), 0)), 1)}
            if not q: r['limit_steel'] = .8*fyk
            r['ok'] = bool(f.max() <= c and (q or -g.min() <= .8*fyk)); bad += [] if r['ok'] else [r['forces']]; o['SLS'].append(r)
    if slender:
        w = s.As*s.fyd/(s.A*s.fcd); n = NE/(s.A*s.fcd); o['slenderness_11_2_1'] = {}
        for k, L, I in (('M_y', slender.effective_length_y, s.Iy), ('M_z', slender.effective_length_z, s.Iz)):
            la = L*1e3/math.sqrt(I/s.A); lm = 20/(1+.2*slender.effective_creep)*math.sqrt(1+2*w)*(1.7-slender.moment_ratio)/math.sqrt(n) if n > 0 else 1e9; o['slenderness_11_2_1'][k] = {'slenderness': round(la, 1), 'limit': round(lm, 1), 'second_order_may_be_left_out': bool(la < lm)}
            if la >= lm: bad.append('slender for '+k); note.append('Slender for %s: add the second order moments (cl. 11.3) to the forces and check again. They are not added here.' % k)
    else: note.append('Slenderness was not checked (give slender). Second order moments are not added.')
    if curve_N:
        o['interaction_at_N'] = {'%g kN' % N: [{'M_y': round(a/1e6, 1), 'M_z': round(b/1e6, 1)} for a, b in s.curve(N*1e3, 24)] if Nt < N*1e3 < Nc else 'outside the axial strength' for N in curve_N}
    o['N_against_M_y_kN_kNm'] = {}
    for t, k in ((0, 'top pressed'), (math.pi, 'bottom pressed')): S = s.strips(t); o['N_against_M_y_kN_kNm'][k] = [[round(N/1e3, 1), round(s.at(S, N)[0]/1e6, 1)] for N in np.linspace(Nt*.999, Nc*.999, 21)]
    if curvature_N is not None:
        if not Nt < curvature_N*1e3 < Nc: raise MidasError('curvature_at_N is outside the axial strength.')
        o['moment_curvature'] = {}
        for g, k in ((1, 'top pressed'), (-1, 'bottom pressed')):
            Q = s.bend(curvature_N*1e3, g); y = next((q for q in Q if q[2] >= s.fyd/ES*1e3), None); Z = Q[::4]+[Q[-1]]*(len(Q) % 4 != 1); o['moment_curvature'][k] = {'curvature_per_m': [round(q[0], 6) for q in Z], 'moment_kNm': [round(q[1], 1) for q in Z], 'at_first_yield': y and {'curvature_per_m': round(y[0], 6), 'moment_kNm': round(y[1], 1)}, 'ductility': y and round(Q[-1][0]/y[0], 2)}
    if (s.B[:, 6] == 0).any(): note.append('Tendons: horizontal branch at 0.87 fpk/1.15; the strain of the concrete from the prestress itself is left out (safe side).')
    return dict({'passed': not bad, 'not_ok': list(dict.fromkeys(bad))}, **o, notes=note+['fcd = 0.67 fck/1.5, parabola and rectangle to 3.5 per mille (Eq. 6.21, 6.22), bars with a horizontal branch at fyk/1.15 (cl. 8.2.1).', 'Not covered: moments from imperfections and slenderness, shear, crack width, ties, seismic detailing, buckling of thin walls.', 'A responsible engineer must check it.'])
