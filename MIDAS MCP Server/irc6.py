"""Loads of IRC:6-2017 worked out by hand formulas, for one member or one support at a time. Units kN, m, degrees, C. No MIDAS needed."""
import itertools, math
from types import SimpleNamespace as NS
import numpy as np
import loads
from irc112 import result, row
import windload as WL
from loads import AXLES, congestion, footway, impact, lanes_for
from midas_client import MidasError
NOTE = 'By the formulas of IRC:6-2017. A responsible engineer must check it.'
def res(o, checks=(), notes=()): r = result(o, checks, notes); r['notes'][-1] = NOTE; return r
KIND = {'Class A': 'A', 'Class B': 'A', 'Class 70R wheeled': 'W', 'Class 70R tracked': 'T', 'SV 385 t': 'S'}
GAP = {'Class A': 20.0, 'Class B': 20.0, 'Class 70R wheeled': 30.0, 'Class 70R tracked': 30.0}       # clear distance of two trains
WEIGHT = {'Class A': 554, 'Class B': 332, 'Class 70R wheeled': 1000, 'Class 70R tracked': 700, 'SV 385 t': 3850}

# ------------------------------------------------------------------ live load on simple and continuous beams
class Beam:
    """Continuous beam of constant stiffness on rigid supports, with free overhangs at both ends"""
    def __init__(self, spans, over, at=()):
        self.S = S = np.concatenate([[0], np.cumsum(spans)]); self.o = over; self.L = S[-1]; n = len(S); self.X = np.unique(np.concatenate([[-over]]+[np.linspace(a, b, 121) for a, b in zip(S[:-1], S[1:])]+[[self.L+over], list(at)])); l = np.diff(S)
        A = np.eye(n)
        for i in range(1, n-1): A[i, i-1:i+2] = l[i-1], 2*(l[i-1]+l[i]), l[i]
        Ai = np.linalg.inv(A); self.MS = np.zeros((len(self.X), n))                # moment at each support for a unit load at X
        for j, a in enumerate(self.X):
            r = np.zeros(n)
            if a < 0: r[0] = a
            elif a > self.L: r[-1] = self.L-a
            else:
                k = min(max(int(np.searchsorted(S, a, 'right'))-1, 0), n-2); x, L = a-S[k], l[k]
                if 0 < k: r[k] -= x*(L-x)*(2*L-x)/L
                if k+1 < n-1: r[k+1] -= x*(L-x)*(L+x)/L
            self.MS[j] = Ai@r
    def line(self, what, x):
        """Influence line at the grid: M or V (just right of x, or left with V-) at x, R of the support at x"""
        S, X, M = self.S, self.X, self.MS
        if what == 'R':
            i = int(np.argmin(abs(S-x))); return (self.line('V', S[i]) if i < len(S)-1 else (X > self.L)*1.0)-(self.line('V-', S[i]) if i else -1.0*(X < 0))
        k = min(max(int(np.searchsorted(S, x-1e-9 if what == 'V-' else x+1e-9, 'right'))-1, 0), len(S)-2); a, L = S[k], S[k+1]-S[k]; t = (x-a)/L; on = (X >= a) & (X <= S[k+1])
        if what == 'M': return M[:, k]*(1-t)+M[:, k+1]*t+np.where(on, np.where(X <= x, (X-a)*(1-t), (S[k+1]-X)*t), 0)
        left = X < x-1e-9 if what == 'V' else X < x-1e-9; u = np.where(on, np.where(left, -(X-a)/L, (S[k+1]-X)/L), 0)
        if what == 'V-': u = np.where(on, np.where(X <= x-1e-9, -(X-a)/L, (S[k+1]-X)/L), 0); u[np.isclose(X, x)] = -(x-a)/L
        return (M[:, k+1]-M[:, k])/L+u
def axles(name):
    P, d = AXLES[name]; return np.array(P, float), np.array([0]+list(itertools.accumulate(d)), float)
def sweep(X, Y, name, trains, gap, one_way, step=.05):
    """Greatest and least effect of one to three trains on the influence line Y(X), axles exactly, tracks as a line load"""
    s = np.arange(X[0]-140, X[-1]+step, step); V = []
    if name == 'Class 70R tracked':
        C = np.concatenate([[0], np.cumsum((Y[1:]+Y[:-1])/2*np.diff(X))]); V.append((700/4.57*(np.interp(s+4.57, X, C)-np.interp(s, X, C)), 4.57))
    else:
        P, D = axles(name)
        for Q, E in ((P, D),) if one_way else ((P, D), (P[::-1], D[-1]-D[::-1])): V.append((sum(q*np.interp(s+e, X, Y, left=0, right=0) for q, e in zip(Q, E)), D[-1]))
    hi = lo = 0.0
    for v, l in V:
        hi, lo = max(hi, v.max()), min(lo, v.min())
        if trains > 1 and name in GAP:
            g0 = gap or GAP[name]; n = len(v)
            for g in np.arange(g0, max(g0+.1, X[-1]-X[0]-l), .5):
                w = v.copy()
                for i in range(1, trains):
                    k = int(round(i*(l+g)/step))
                    if k < n: w[:n-k] += v[k:]
                hi, lo = max(hi, w.max()), min(lo, w.min())
    return hi, lo
def reduction(n): return 1.0 if n <= 2 else .9 if n == 3 else .8
def live_effects(spans, overhang, sections, combos, steel, impact_span, trains, gap, one_way, reduce):
    """cl. 204, 205, 208. combos = [(name, [(vehicle, lanes, kerb eccentricity or None)])]"""
    B = Beam(spans, overhang, [s['x'] for s in sections]); Li = impact_span or min(spans); need = sorted({v for _, c in combos for v, _ in c}); E = {}; X = B.X; big = {}
    for s in sections:
        if not -1e-9 <= s['x'] <= B.L+1e-9: raise MidasError('Section %.2f m is outside the bridge of %.2f m.' % (s['x'], B.L))
        for w in s['of']:
            Y = B.line({'moment': 'M', 'shear': 'V' if s['x'] < B.L-1e-6 else 'V-', 'reaction': 'R'}[w], s['x'])
            if w == 'shear' and 1e-6 < s['x'] < B.L-1e-6: Z = B.line('V-', s['x'])
            else: Z = Y
            for v in need:
                hi, lo = sweep(X, Y, v, trains, gap, one_way); a = sweep(X, Z, v, trains, gap, one_way) if Z is not Y else (hi, lo); hi, lo = max(hi, a[0]), min(lo, a[1])
                f = 1+impact(KIND[v], Li, steel); E[(round(s['x'], 6), w, v)] = hi*f, lo*f
    o = []
    for n, c in combos:
        k = sum(m*(2 if v.startswith('Class 70R') else 1) for v, m in c if v != 'SV 385 t'); r = reduction(k) if reduce else 1.0; q = {'case': n, 'lanes': k, 'lane_factor': r, 'effects': []}
        for s in sections:
            for w in s['of']: q['effects'].append({'x_m': s['x'], 'effect': w, 'max': r*sum(m*E[(round(s['x'], 6), w, v)][0] for v, m in c), 'min': r*sum(m*E[(round(s['x'], 6), w, v)][1] for v, m in c)})
        o.append(q)
    env = [{'x_m': e['x_m'], 'effect': e['effect'], 'max': max((q['effects'][i]['max'], q['case']) for q in o), 'min': min((q['effects'][i]['min'], q['case']) for q in o)} for i, e in enumerate(o[0]['effects'])]; cg = congestion(max(spans))
    return res({'impact_span_m': Li, 'impact_factors': {v: 1+impact(KIND[v], Li, steel) for v in need}, 'congestion_factor': cg, 'cases': o, 'envelope': env}, notes=['With impact and lane reduction (Table 8), without the congestion factor: multiply by it for the check with congestion (cl. 209 of Table 7; not for a special vehicle).', '70R fills two design lanes. Whole carriageway as one beam; the share of each girder is a separate step.']+([] if len(spans) == 1 else ['Constant stiffness over all spans.']))
def factors(L, steel, carriageway, width):
    o = {'impact': {k: 1+impact(c, L, steel) for k, c in (('Class A or B', 'A'), ('70R wheeled', 'W'), ('70R tracked', 'T'), ('special vehicle', 'S'))}, 'congestion_factor': congestion(L)}
    if carriageway: n = lanes_for(carriageway); o.update(design_lanes=n, lane_factor=reduction(n))
    if width: o['footway_kN_per_m2'] = {'normal': footway(L, width, False), 'crowded_place': footway(L, width, True)}
    return res(o, notes=['Impact cl. 208, lanes Table 6, reduction Table 8, congestion Table 7, footway cl. 206.3 (span and width of the footway).'])

# ------------------------------------------------------------------ horizontal forces on bearings, cl. 211.5
def bearing_forces(kind, Fh, a, mu_hi=.05, mu_lo=.03):
    """a: loads on the bearings, kN"""
    h = max(mu_hi, mu_lo)
    if kind == 'simple': R = a['Rg']+a['Rq']; fr = h*R; x, y = Fh-fr, Fh/2+fr; return res({'fixed_bearing_kN': max(x, y), 'fixed_first_formula_kN': x, 'fixed_second_formula_kN': y, 'free_bearing_kN': fr}, notes=['cl. 211.5.1.1. Rg, Rq: dead and live load reaction at the free end.'])
    if kind == 'no_bearings': return res({'each_support_kN': max(Fh/2, h*a['Rg'])}, notes=['cl. 211.5.1.2, spans up to 10 m that rest on the support itself.'])
    if kind == 'elastomeric': return res({'each_support_kN': Fh/2+a['shear_rating']*a['movement']}, notes=['cl. 211.5.1.3: Fh / 2 + shear rating x movement of the deck.'])
    if kind == 'pier':
        A = (a['Fh_left']+a['Fh_right'])/2+mu_hi*a['R_far_max']-mu_lo*a['R_near_min']; B = a['Fh_right']-mu_lo*a['R_far_min']+mu_hi*a['R_near_max']; return res({'force_on_pier_kN': max(A, B), 'pushed_by_far_friction_kN': A, 'pushed_by_near_friction_kN': B}, notes=['cl. 211.5.1.1 and the commentary to it. The pier carries the fixed bearings of the right span and the free bearings of the left span. near = free bearings of the left span on this pier, far = free bearings of the right span on the next support.'])
    n = a['others']; L, R = a['R_left'], a['R_right']; o = []
    for s, x, y in (('towards +', R, L), ('towards -', L, R)):
        sh = Fh <= 2*h*x; v = Fh/(1+n)+mu_hi*x-mu_lo*y if sh else Fh-h*(x+y); o.append({'direction': s, 'shared': sh, 'force_kN': v})
    return res({'fixed_bearing_kN': max(x['force_kN'] for x in o), 'cases': o}, notes=['cl. 211.5.2 and Table 14: R_left, R_right = sum of the dead and live reactions at the free bearings on each side of the fixed one; others = number of free bearings (supports) that share. Friction that adds is taken with %.2f, friction that relieves with %.2f.' % (mu_hi, mu_lo)])

# ------------------------------------------------------------------ water, centrifugal, buoyancy, collision, barge, snow, railing
KW = {'square': 1.5, 'circular': .66, 'triangular_nose_30_or_less': .5, 'triangular_nose_30_60': .7, 'triangular_nose_60_90': .9, 'arcs_equilateral': .45, 'arcs_90': .5}
def water(V, hfl, scour, parts, angle, extra):
    """cl. 210: V2 falls from 2 V2 at the water level to 0 at the scour level"""
    H = hfl-scour; o = []; tot = {}
    if H <= 0: raise MidasError('The scour level must be below the water level.')
    v2 = lambda z: 2*V*V*min(1, max(0, (z-scour)/H)); A = sorted({abs(angle)+extra, abs(abs(angle)-extra)}|({0.0} if abs(angle) <= extra else set()), reverse=True)
    for t in A:
        c, s = math.cos(math.radians(t))**2, math.sin(math.radians(t))**2
        for p in parts:
            z1, z2 = max(p['bottom'], scour), min(p['top'], hfl); h = max(0, z2-z1); ka = p.get('K') or KW[p['shape']]; kn = p.get('K_normal') or (ka if p['shape'] == 'circular' else 1.5); q = lambda k, z, f: .52*k*v2(z)*f
            along = [q(ka, z, c) for z in (z2, z1)]; across = [q(kn, z, s) for z in (z2, z1)]; F = [sum(along)/2*h*p['width'], sum(across)/2*h*p.get('length', p['width'])]; g = lambda P: z1+h/3*(2*P[0]+P[1])/sum(P) if sum(P) else z1
            o.append({'angle_deg': t, 'part': p['name'], 'pressure_top_kN_m2': [along[0], across[0]], 'pressure_bottom_kN_m2': [along[1], across[1]], 'force_along_pier_kN': F[0], 'force_across_pier_kN': F[1], 'level_of_force_m': [g(along), g(across)]}); T = tot.setdefault(t, [0, 0, 0, 0]); T[0] += F[0]; T[1] += F[1]; T[2] += F[0]*(g(along)-scour); T[3] += F[1]*(g(across)-scour)
    return res({'parts': o, 'totals': [{'angle_deg': t, 'force_along_pier_kN': T[0], 'force_across_pier_kN': T[1], 'moment_at_scour_along_kNm': T[2], 'moment_at_scour_across_kNm': T[3]} for t, T in tot.items()]}, notes=['cl. 210.2 to 210.5: 52 K V2 in kg/m2 with 100 kg = 1 kN; the current is turned by %g degrees either way. Along the pier = in the plane of the pier wall. Add 250 mm head difference for piers of a bridge with a floor that blocks the flow (210.7).' % extra])
def railing(q, post, height): return res({'rail_moment_kNm': q*post**2/8, 'rail_shear_kN': q*post/2, 'post_force_kN': q*post, 'post_moment_kNm': q*post*height}, notes=['cl. 206.5: %.2f kN/m sideways and downwards on the top rail, each on its own direction. The clause does not apply to crash barriers.' % q])
def centrifugal(W, V, R, h): C = W*V*V/(127*R); return res({'force_kN': C, 'moment_at_road_kNm': 1.2*C, 'moment_at_level_kNm': (1.2+h)*C}, notes=['cl. 212: C = W V2 / (127 R), 1.2 m above the road, no impact.'])
def buoyancy(weight, area, head, share, factor): U = 10*area*head*share; return res({'uplift_kN': U, 'safety': weight*factor/U}, [row('Safety against uplift', weight*factor/U, 1.0, weight*factor >= U, '213', '-, at least')], ['Full buoyancy for foundations on sand, with 10 kN/m3 of water; 15 % of the volume as pore pressure for concrete checks (cl. 213.2, 213.3).'])
def collision(speed, protected, foot_bridge):
    f = max(.5, (speed/60)**2); B = {'main': (500, 1000, '0.75 to 1.5 m above the road'), 'residual': (100, 100, '1 to 3 m above the road') if foot_bridge else (250, 500, '1 to 3 m above the road')}
    return res({'speed_factor': f, 'forces': {k: {'normal_kN': a*f, 'parallel_kN': b*f, 'height': h} for k, (a, b, h) in B.items() if not (protected and k == 'main')}}, notes=['Table 22 with the factor (v/60)2, at least 0.5. Behind a proper crash barrier only the residual part. Normal and parallel do not act together. Not needed from 4.5 m clear distance.'])
def barge(dwt, speed, CH, depth):
    KE = 500*CH*dwt*speed**2; a = 3100*(math.sqrt(1+1.3e-7*KE)-1); P = (6e4*a if a < 100 else 6e6+1600*a)/1e3; o = {'energy_Nm': KE, 'damage_mm': a, 'force_kN': P}
    if depth: o['force_per_m_kN'] = P/depth
    return res(o, notes=['cl. 219: KE = 500 CH W V2 (t, m/s), aB = 3100 ((1 + 1.3e-7 KE)^0.5 - 1).'])
def snow(L, density, depths, width, live): return res({'cases': [{'depth_m': t, 'line_load_kN_m': density*width*t, 'mid_moment_kNm': density*width*t*L*L/8, 'quarter_moment_kNm': density*width*t*L*L*3/32, 'support_shear_kN': density*width*t*(L/2), 'live_load': 'wheeled and tracked' if t <= .25 else 'tracked only' if t <= .5 else 'none'} for t in depths]}, notes=['cl. 220 with a density of %.1f kN/m3.' % density])

# ------------------------------------------------------------------ earth pressure, cl. 214
def ka_(phi, delta, alpha, beta, lam=0, ratio=1.0, passive=False):
    r = math.radians; p, d, a, b, l = r(phi), r(delta), r(alpha), r(beta), r(lam)
    if passive: n = math.cos(p+a-l)**2; k = math.cos(d-a+l); in_ = math.sin(p+d)*math.sin(p+b-l)/(math.cos(a-b)*k); s = -1
    else: n = math.cos(p-l-a)**2; k = math.cos(d+a+l); in_ = math.sin(p+d)*math.sin(p-b-l)/(math.cos(a-b)*k); s = 1
    if in_ < 0: raise MidasError('The slope of the fill is too steep for the angle of friction%s: the formula has no solution.' % (' in an earthquake' if lam else ''))
    q = 1+s*math.sqrt(in_)
    if passive and q <= 0: raise MidasError('The passive formula breaks down for these angles.')
    return ratio*n/(math.cos(l)*math.cos(a)**2*k)/q**2
def split(F, delta, alpha): t = math.radians(delta+alpha); return {'force_kN_per_m': F, 'horizontal_kN_per_m': F*math.cos(t), 'vertical_kN_per_m': F*math.sin(t)}
def earth(phi, gamma, H, delta, alpha, beta, heq, cohesion, q, gamma_sub, water_depth, rest, passive, Ah, Av, gs):
    d = min(2*phi/3, 22.5) if delta is None else delta; K = ka_(phi, d, alpha, beta); o = {'delta_deg': d, 'Ka': K, 'active': dict({'pressure_at_base_kN_m2': K*gamma*H, 'point_above_base_m': .42*H}, **split(K*gamma*H*H/2, d, alpha)), 'least_fluid_pressure_at_base_kN_m2': 4.8*H}
    if cohesion: p0, p1 = -2*cohesion*math.sqrt(K), K*gamma*H-2*cohesion*math.sqrt(K); z = 2*cohesion/(gamma*math.sqrt(K)); o['cohesive'] = {'at_top_kN_m2': p0, 'at_base_kN_m2': p1, 'depth_without_pressure_m': z, 'force_kN_per_m': max(0, p1*(H-z)/2)}
    p = gamma*heq+q
    if p: o['surcharge'] = dict({'pressure_kN_m2': K*p, 'point_above_base_m': .5*H}, **split(K*p*H, d, alpha)); o['total_pressure_at_base_kN_m2'] = K*(gamma*H+p)
    if rest: o['at_rest'] = {'K0': 1-math.sin(math.radians(phi)), 'pressure_at_base_kN_m2': (1-math.sin(math.radians(phi)))*gamma*H, 'force_kN_per_m': (1-math.sin(math.radians(phi)))*gamma*H*H/2}
    if passive: Kp = ka_(phi, d, alpha, beta, passive=True); o['passive'] = dict({'Kp': Kp, 'pressure_at_base_kN_m2': Kp*gamma*H, 'point_above_base_m': H/3}, **split(Kp*gamma*H*H/2, d, -alpha)); o['passive']['with_cohesion_kN_m2'] = Kp*gamma*H+2*cohesion*math.sqrt(Kp)
    if Ah:
        al = math.radians(alpha); be = math.radians(beta); C = []
        def quake(dd, k): return max(((ka_(phi, dd, alpha, beta, math.degrees(math.atan(k*Ah/(1+s*Av))), 1+s*Av), s, math.degrees(math.atan(k*Ah/(1+s*Av)))) for s in (1, -1)))
        for s in (1, -1): l = math.degrees(math.atan(Ah/(1+s*Av))); c = ka_(phi, d, alpha, beta, l, 1+s*Av); C.append({'sign_of_Av': '+' if s > 0 else '-', 'lambda_deg': l, 'Ca': c})
        Ca, s, l = quake(d, 1); W = gamma*H*H/2; e = {'cases': C, 'Ca': Ca, 'total': split(Ca*W, d, alpha), 'static': split(K*W, d, alpha), 'increment': dict(split((Ca-K)*W, d, alpha), point_above_base_m=H/2)}
        if p: f = math.cos(al)/math.cos(al-be); e['surcharge'] = {'total': split(Ca*p*H*f, d, alpha), 'static': split(K*p*H*f, d, alpha), 'increment': dict(split((Ca-K)*p*H*f, d, alpha), point_above_base_m=.66*H)}
        if passive: e['Cp'] = min(ka_(phi, d, alpha, beta, math.degrees(math.atan(Ah/(1+s*Av))), 1+s*Av, True) for s in (1, -1))
        if gamma_sub:
            ds = d/2; k = gs/(gs-1); Cs, _, ls = quake(ds, k); Ks = ka_(phi, ds, alpha, beta); w = gamma_sub*H*H/2; e['submerged'] = {'delta_deg': ds, 'lambda_deg': ls, 'Ka': Ks, 'Ca': Cs, 'total': split(Cs*w, ds, alpha), 'static': split(Ks*w, ds, alpha), 'increment': dict(split((Cs-Ks)*w, ds, alpha), point_above_base_m=H/2), 'note': 'water pressure is extra'}
            if water_depth:
                th = lambda C_, a_: C_*math.cos(math.radians(a_+alpha)); kh, cd, cw = th(K, d), th(Ca, d), th(Cs, ds); hw = water_depth; L = layers(H, hw, gamma, gamma_sub, kh, cd, cw, p); e['partly_submerged'] = {'Ka_horizontal': kh, 'Ca_horizontal_dry': cd, 'Ca_horizontal_submerged': cw, 'increment_by_layers': L}
        o['earthquake'] = e
    return res(o, notes=['cl. 214.1. Static force of dry fill at 0.42 H, surcharge at 0.5 H; the earthquake increment at 0.5 H, that of the surcharge at 0.66 H.', 'Horizontal and vertical parts are across and along the wall; alpha = lean of the back of the wall from the vertical.', 'The pressure must not be less than that of a fluid of 480 kg/m3.'])
def layers(H, hw, g, gs, kh, cd, cw, q):
    """cl. 214.1.2.5, partly submerged fill: increment with distribution 3 (C-K)(H-z)/H for the fill and 2 (C-K)(H-z)/H for the surcharge"""
    zw = H-hw; o = []
    for n, z1, z2, c in (('dry', 0, zw, cd), ('submerged', zw, H, cw)):
        for f, k, P in (('fill', 3, (g*z1 if n == 'dry' else g*zw+gs*(z1-zw), g*z2 if n == 'dry' else g*zw+gs*(z2-zw))), ('surcharge', 2, (q, q))):
            if f == 'surcharge' and not q: continue
            K = [k*(c-kh)*(H-z)/H for z in (z1, z2)]; D = z2-z1; F = D/6*(2*P[0]*K[0]+P[0]*K[1]+P[1]*K[0]+2*P[1]*K[1]); M = D*D/12*(3*P[0]*K[0]+P[0]*K[1]+P[1]*K[0]+P[1]*K[1])
            if D > 0: o.append({'layer': n, 'part': f, 'from_m': z1, 'to_m': z2, 'factor': K, 'force_kN_per_m': F, 'moment_at_its_bottom_kNm_per_m': M, 'point_above_its_bottom_m': M/F if F else 0})
    return o

# ------------------------------------------------------------------ temperature, cl. 215
def effective_temperature(tmax, tmin, metal, snowbound):
    lo, hi, m, d, up, dn = loads.bridge_temperature(tmax, tmin, metal, snowbound)
    return res({'bridge_max_C': hi, 'bridge_min_C': lo, 'mean_C': m, 'setting_range_C': [m-d, m+d], 'rise_C': up, 'fall_C': dn}, notes=['cl. 215.2 and Table 15 of Amendment 6: %s, closed at the mean of the shade temperatures -/+ %d C. The rise counts from the lower closing temperature, the fall from the upper one.' % ('metal 15 C above and 10 C below the shade temperatures' if metal and not snowbound else 'metal in a snowbound area, +50 to -35 C' if metal else 'concrete and steel with a concrete deck: 4 C above the highest shade temperature', d)])
def gradient(strips_, E, alpha, spans, slab_steel, depths, factor_support, surfacing=.05, deck=None, old=False):
    """cl. 215.3 for a section of horizontal strips (depth from the top, width): stresses that hold themselves in balance, and those of continuity"""
    h = max(b for _, b, _ in strips_); Z = sorted({z for a, b, _ in strips_ for z in (a, b)}); W = lambda z: sum(w for a, b, w in strips_ if a-1e-12 <= z < b-1e-12); A = sum((b-a)*w for a, b, w in strips_); S = sum((b-a)*w*(a+b)/2 for a, b, w in strips_); x = S/A; I = sum(w*(b-a)**3/12+w*(b-a)*((a+b)/2-x)**2 for a, b, w in strips_); o = {'area_m2': A, 'inertia_m4': I, 'centroid_from_top_m': x}; cool, heat = None, None; heat, cool = loads.strips(h, slab_steel, surfacing, deck, old)
    M_support = {1: 0, 2: 1.5}.get(spans, 1.2) if factor_support is None else factor_support
    for n, T in (('heating', heat), ('cooling', cool)):
        F = M = 0; K = sorted(set(Z)|{q for t in T for q in t[:2]}|set(depths)); t_at = lambda z, side: sum(np.interp(z, (a, b), (p, q)) for a, b, p, q in T if (a-1e-12 <= z < b-1e-12 if side > 0 else a+1e-12 < z <= b+1e-12)); parts = []
        for a, b in zip(K, K[1:]):
            w = W((a+b)/2); p, q = t_at(a, 1), t_at(b, -1); f = E*alpha*w*(b-a)*(p+q)/2
            if abs(f) < 1e-9: continue
            zc = a+(b-a)/3*(p+2*q)/(p+q) if p+q else (a+b)/2; F += f; M += f*(x-zc); parts.append({'from_m': a, 'to_m': b, 'temperatures_C': [p, q], 'force_kN': f, 'arm_m': x-zc})
        tz = lambda z: t_at(z, 1) if z < h-1e-9 else t_at(z, -1); s = lambda z, m: (E*alpha*tz(z)-F/A-(M-m)*(x-z)/I)/1e3; P = sorted(set(depths) or set(K))
        o[n] = {'parts': parts, 'restraint_force_kN': F, 'restraint_moment_kNm': M, 'stresses': [{'depth_m': z, 'temperature_C': tz(z), 'restraint_MPa': E*alpha*tz(z)/1e3, 'from_force_MPa': -F/A/1e3, 'from_moment_MPa': -M*(x-z)/I/1e3, 'balanced_MPa': s(z, 0), 'with_continuity_MPa': s(z, M_support*M) if M_support else None} for z in P], 'continuity_moment_kNm': M_support*M}
    return res(o, notes=['Compression is positive. '+('Fig. 17a of IRC:6-2017 before Amendment 6.' if old else 'Fig. 15 and Tables 15A to 15C of IRC:6 (Amendment 6), surfacing %g mm.' % (surfacing*1000))+' The stress with continuity is at the inner support (moment factor %g: 1.5 for two equal spans, 1.2 for three).' % M_support])

# ------------------------------------------------------------------ wind by hand, cl. 209
def wind_new(speed, terrain, H, b, d, L, drag, gap, spacing, live_height, parapet_height, pier, span, pier_height, years, hills, place, angle, truss, before_deck, girder, number, face, camber, foot):
    """cl. 209 of Amendment 10"""
    wide = WL.both_columns(span or L, pier_height or H); years = years or (10 if before_deck else 100); s = WL.site(speed, terrain, H, years, hills, place); P, how = WL.force_pressure(s, terrain, wide); cd = lambda dd: drag if not isinstance(drag, str) else WL.drag(drag, b, dd, before_deck, girder, gap, spacing, number, face, camber); fit, way = WL.along(truss, wide, angle); fitl, wayl = WL.along(False, wide, angle)
    o = dict({k: s[k] for k in ('k1', 'k2', 'k2_hourly', 'k3', 'k4', 'speed_m_s', 'pressure_N_m2', 'hourly_speed_m_s', 'hourly_pressure_N_m2')}, return_period_years=years, gust_factor=WL.GUST[terrain], used_pressure_N_m2=P, used_from=how, drag_factor=cd(d), live_load_allowed=s['speed_m_s'] <= WL.LIVE_LIMIT); high = 1.5 if foot else 3.0
    def forces(p, tag, c): f = max(p*c, WL.least_foot_bridge(terrain) if foot else 0)*d*L/1e3; o[tag] = {'pressure_N_m2': p, 'drag_factor': c, 'across_kN': fit*f, 'along_kN': way*f, 'vertical_kN': p*b*L*WL.CL/1e3, 'eccentricity_of_vertical_m': b/4}; return o[tag]
    forces(P, 'without_live_load', cd(d)); cut = 1.0
    if live_height:
        cut = min(1.0, (WL.LIVE_LIMIT/s['speed_m_s'])**2); P2 = WL.force_pressure(WL.site(speed, terrain, live_height, years, hills, place), terrain, wide)[0]*cut; r = forces(P*cut, 'with_live_load', cd(max(d, high))); hl = max(0, high-parapet_height); f = P2*hl*L*(1.45 if truss else 1.2)/1e3
        r.update(speed_m_s=s['speed_m_s']*math.sqrt(cut), live_load_pressure_N_m2=P2, live_load_area_m2=hl*L, live_load_across_kN=fitl*f, live_load_along_kN=wayl*f, total_across_kN=r['across_kN']+fitl*f, total_along_kN=r['along_kN']+wayl*f, height_of_total_above_soffit_m=(r['across_kN']*d/2+fitl*f*(d+hl/2))/(r['across_kN']+fitl*f))
        if cut < 1: r['reduced_to_m_s'] = WL.LIVE_LIMIT
    if pier:
        sp = WL.site(speed, terrain, pier.get('height') or H, years, hills, place); pp, hp = WL.force_pressure(sp, terrain, wide); f = lambda q: {'pressure_N_m2': q, 'across_kN': fit*q*pier['area']*pier['drag']/1e3, 'along_kN': way*q*pier['area']*pier['drag']/1e3}
        o['pier'] = {'without_live_load': f(pp)}
        if live_height: o['pier']['with_live_load'] = f(pp*cut)
    return res(o, notes=['cl. 209 of Amendment 10 (in force since 1 October 2026): Vz = Vb k1 k2 k3 k4, p = 0.6 Vz2; %s.' % ('span above 40 m or pier above 20 m: the larger of column 2 and column 3 of Table 5, with the skew factors of Table 6' if wide else 'column 2 of Table 5, no gust factor, along the bridge %d %%' % (50 if truss else 25)), 'No live load when the design wind speed at the deck is above 36 m/s: the case with live load is then worked out for 36 m/s.', 'The vertical force acts up or down, a quarter of the deck width off the centre.'])
def wind(speed, terrain, H, b, d, L, drag, gap, spacing, live_height, parapet_height, G, pier):
    hs, ps = loads.WINDH, loads.WIND[terrain]
    def at(H_, v): V = float(np.interp(H_, hs, ps[0]))*v/33; return V, float(np.interp(H_, hs, ps[1]))*(v/33)**2
    V, P = at(H, speed); q = NS(deck_width=b, depth=d, kind=drag, girder_spacing=spacing, clear_gap=gap); CD = loads.drag(q) if isinstance(drag, str) else drag; o = {'speed_m_s': V, 'pressure_N_m2': P, 'drag_factor': CD}
    def forces(p, tag, lv=0): f = p*d*L*G*CD/1e3; o[tag] = {'pressure_N_m2': p, 'across_kN': f, 'along_kN': .25*f, 'vertical_kN': p*b*L*G*.75/1e3}; return o[tag]
    forces(P, 'without_live_load')
    if live_height:
        v = min(speed, 36); V2, P2 = at(live_height, v); r = forces(P2, 'with_live_load'); a = max(0, 3-parapet_height)*L; f = P2*a*G*1.2/1e3; r.update(speed_m_s=V2, live_load_area_m2=a, live_load_across_kN=f, live_load_along_kN=.25*f, total_across_kN=r['across_kN']+f, total_along_kN=r['along_kN']+.25*f, height_of_total_above_soffit_m=(r['across_kN']*d/2+f*(d+max(0, 3-parapet_height)/2))/(r['across_kN']+f))
        if speed > 36: r['basic_speed_used'] = 36.0
    if pier: f = lambda p: {'across_kN': p*pier['area']*G*pier['drag']/1e3, 'along_kN': .25*p*pier['area']*G*pier['drag']/1e3}; o['pier'] = {k: f(o[k]['pressure_N_m2']) for k in ('without_live_load', 'with_live_load') if k in o}
    return res(o, notes=['OLD RULE, replaced by Amendment 10 on 1 October 2026: use terrain TC1 to TC4 for a new design. cl. 209, Table 12. Gust factor %.2f. No live load above a basic wind speed of 36 m/s at the deck.' % G])

# ------------------------------------------------------------------ combinations of known effects
FAC = {  # (adding, relieving) of the permanent loads; leading, accompanying of the live load, wind, temperature; surcharge
 'strength': dict(dead=(1.35, 1), surfacing=(1.75, 1), earth=(1.5, 1), prestress=(1, 1), other=(1, 1), live=(1.5, 1.15), wind=(1.5, .9), thermal=(1.5, .9), surcharge=1.2, special=1.15, special_thermal=.9),
 'rare': dict(dead=(1, 1), surfacing=(1.2, 1), earth=(1, 1), prestress=(1.1, .9), other=(1, 1), live=(1, .75), wind=(1, .6), thermal=(1, .6), surcharge=.8, special=1.0, special_thermal=.6),
 'frequent': dict(dead=(1, 1), surfacing=(1.2, 1), earth=(1, 1), prestress=(1.1, .9), other=(1, 1), live=(.75, .2), wind=(.6, .5), thermal=(.6, .5), surcharge=0, special=.75, special_thermal=.5),
 'quasi_permanent': dict(dead=(1, 1), surfacing=(1.2, 1), earth=(1, 1), prestress=(1.1, .9), other=(1, 1), live=(0, 0), wind=(0, 0), thermal=(0, .5), surcharge=0, special=0, special_thermal=.5),
 'foundation_1': dict(dead=(1.35, 1), surfacing=(1.75, 1), earth=(1.5, 1), prestress=(1, 1), other=(1, 1), live=(1.5, 1.15), wind=(1.5, .9), thermal=(.9, .9), surcharge=1.2, special=1.15, special_thermal=.9),
 'foundation_2': dict(dead=(1, 1), surfacing=(1, 1), earth=(1.3, .85), prestress=(1, 1), other=(1, 1), live=(1.3, 1), wind=(1.3, .8), thermal=(.8, .8), surcharge=1.0, special=1.0, special_thermal=.8),
 'construction': dict(dead=(1.35, 1), surfacing=(1.75, 1), earth=(1.5, 1), prestress=(1, 1), other=(1, 1), construction_dead=(1.35, 1), live=(1.5, 1.5), wind=(1.5, .9), thermal=(1.5, .9), surcharge=1.2),
 'construction_rare': dict(dead=(1, 1), surfacing=(1.2, 1), earth=(1, 1), prestress=(1, 1), other=(1, 1), construction_dead=(1, 1), live=(1, 1), wind=(1, .6), thermal=(1, .6), surcharge=.8),
 'construction_seismic': dict(dead=(1.35, 1), surfacing=(1.75, 1), earth=(1, 1), prestress=(1, 1), other=(1, 1), construction_dead=(1.35, 1), live=(1, 1), wind=(0, 0), thermal=(0, .5), surcharge=.2, quake=.75),
 'accidental': dict(dead=(1, 1), surfacing=(1, 1), earth=(1, 1), prestress=(1, 1), other=(1, 1), live=(.75, .2), wind=(0, 0), thermal=(.5, .5), surcharge=.2, accident=1.0),
 'seismic': dict(dead=(1.35, 1), surfacing=(1.75, 1), earth=(1, 1), prestress=(1, 1), other=(1, 1), live=(0, .2), wind=(0, 0), thermal=(0, .5), surcharge=.2, special=0, special_thermal=0, quake=1.5)}
def combine(limit, E, wind_with_thermal):
    """E: name -> (max, min) of each group; permanent groups are one value twice. Result: every case with its greatest and least total"""
    f = FAC[limit]; o = []; P = [g for g in ('dead', 'surfacing', 'earth', 'prestress', 'other', 'construction_dead') if g in E and g in f]
    if limit.startswith('construction'): E = {('live' if k == 'construction_live' else k): v for k, v in E.items() if k != 'live'}
    pick = lambda g, s: (max if s > 0 else min)(*E[g], 0.0) if g in E else 0.0
    def case(name, terms):
        r = {'case': name}
        for k, s in (('max', 1), ('min', -1)):
            t = {g: s*max(s*E[g][0]*f[g][0], s*E[g][0]*f[g][1]) for g in P}
            r[k] = {'total': sum(t.values())+sum(c*pick(g, s) for g, c in terms), 'permanent': t, 'variable': {g: c*pick(g, s) for g, c in terms if pick(g, s)}}
        r['permanent_adding'] = sum(E[g][0]*f[g][0] for g in P)+max((sum(c*pick(g, s) for g, c in terms) for s in (1, -1)), key=abs); r['permanent_relieving'] = sum(E[g][0]*f[g][1] for g in P)+max((sum(c*pick(g, s) for g, c in terms) for s in (1, -1)), key=abs); o.append(r)
    L = [g for g in ('live',) if g in E]; S = [('surcharge', f['surcharge'])] if 'surcharge' in E else []
    if limit == 'accidental':
        T = [('thermal', .5)] if 'thermal' in E else []; case('accident, live load leading', [('accident', 1.0)]+[(g, .75) for g in L]+S+T); case('accident', [('accident', 1.0)]+[(g, .2) for g in L]+S+T); case('accident without live load', [('accident', 1.0)])
    elif limit in ('seismic', 'construction_seismic'):
        case('earthquake', [('quake', f['quake'])]+[(g, f['live'][1]) for g in L]+S+([('thermal', .5)] if 'thermal' in E else [])); case('earthquake without live load', [('quake', f['quake'])])
    elif limit == 'quasi_permanent': case('quasi-permanent', [('thermal', .5)])
    else:
        if L:
            case('construction load leading' if limit.startswith('construction') else 'live load leading', [('live', f['live'][0])]+S)
            for g, x in (('wind', 'wind'), ('thermal', 'temperature')):
                if g in E: case('live load leading, '+x, [('live', f['live'][0]), (g, f[g][1])]+S)
            if wind_with_thermal and 'wind' in E and 'thermal' in E: case('live load leading, wind and temperature', [('live', f['live'][0]), ('wind', f['wind'][1]), ('thermal', f['thermal'][1])]+S)
        for g, x in (('wind', 'wind'), ('thermal', 'temperature')):
            if g in E and f[g][0]: case(x+' leading', [(g, f[g][0]), ('live', f['live'][1])]+S)
        if 'wind_no_live' in E: case('wind leading, no live load', [('wind_no_live', f['wind'][0])])
        if 'special' in E and 'special' in f: case('special vehicle', [('special', f['special'])]+([('thermal', f['special_thermal'])] if 'thermal' in E else []))
        case('permanent loads only', [])
    a = max(o, key=lambda c: c['max']['total']); b = min(o, key=lambda c: c['min']['total'])
    return {'cases': o, 'greatest': [a['max']['total'], a['case']], 'least': [b['min']['total'], b['case']]}
def combinations(effects, limits, wind_with_thermal):
    E = {k: (v if isinstance(v, (list, tuple)) else (v, v)) for k, v in effects.items() if v is not None}; bad = [k for k in ('dead', 'surfacing', 'earth', 'prestress', 'other', 'construction_dead') if k in E and E[k][0] != E[k][1]]
    if bad: raise MidasError('Permanent loads have one value: '+', '.join(bad))
    if {'seismic', 'construction_seismic'} & set(limits) and 'quake' not in E: raise MidasError('The seismic combination needs quake.')
    if 'accidental' in limits and 'accident' not in E: raise MidasError('The accidental combination needs accident: vehicle collision, barge impact or floating bodies.')
    return res({l: combine(l, E, wind_with_thermal) for l in limits}, notes=['Tables B.2, B.3 and B.4 of Annex B (Amendment 8); special vehicle cl. 204.5.4. Temperature in the strength limit means the uniform change; the gradient may be left out there (IRC:112 cl. 7.3 (4)) but not in service. For max and min each permanent load takes the worse of its two factors; permanent_adding and permanent_relieving use one column for all.', 'Wind and temperature are not combined unless asked. Prestress in the strength limit: factor 1.0, IRC:112 Table 7.1 may ask for others.'])
EQ = {'dead': (1.1, .9), 'surfacing': (1.35, 1), 'earth': (1.5, 1), 'counterweight': (1.1, .9), 'counterweight_uncertain': (1.1, .8), 'live': (1.5, 1.15), 'thermal': (1.5, .9), 'wind': (1.5, .9), 'surcharge': (1.2, 1.2), 'water': (1, 1), 'special': (1.15, 1.15)}
def equilibrium(items, sliding):
    """Table B.1, basic combination. items: {name, group, overturning, restoring}"""
    var = [g for g in ('live', 'wind', 'thermal') if any(i['group'] == g for i in items)] or ['none']; o = []
    for lead in var:
        T = [0.0, 0.0]; R = []
        for i in items:
            g = i['group']; a, b = i.get('overturning', 0), i.get('restoring', 0)
            if g in ('live', 'wind', 'thermal'): fo, fr = EQ[g][0 if g == lead else 1], 0
            elif g in ('surcharge', 'special', 'water'): fo, fr = EQ[g][0], 0
            else: fo, fr = EQ[g]
            T[0] += fo*a; T[1] += fr*b; R.append({'name': i['name'], 'factor': fo if a else fr, 'overturning': fo*a, 'restoring': fr*b})
        o.append({'leading': lead, 'items': R, 'overturning': T[0], 'restoring': T[1], 'use': T[0]/T[1] if T[1] else None})
    w = max(o, key=lambda c: c['use'] if c['use'] is not None else 1e9)
    return res({'cases': o}, [row('Sliding' if sliding else 'Overturning, leading '+w['leading'], w['overturning'], w['restoring'], w['overturning'] <= w['restoring'], 'Table B.1', 'kN' if sliding else 'kNm')], ['Basic combination of Table B.1. Effects that help and vary (live load, wind) are left out. Dead load on both sides of the edge counts as two items.'])
