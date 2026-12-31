"""Formulas of IRC:112-2020 for one member at a time. Geometry in m, forces in kN and kNm, stresses in MPa, bars and steel areas in mm and mm2. Every result names its clause. No MIDAS needed."""
import math
import numpy as np
from midas_client import MidasError
from rcc import ECM, FCTM, cracked
FCD = lambda f: .67*f/1.5
FYD = lambda f: f/1.15
NU = lambda f: .6*(1-min(f, 60)/310)
FYWD = lambda f: min(f, 500)/1.15                                       # eq. 10.7: fyk / 1.15 with fyk up to 500
R = lambda v, n=4: None if v is None else float('%.*g' % (n+2, v))
NOTE = 'By the formulas of IRC:112-2020. A responsible engineer must check it.'
def R_(o):
    """Numbers rounded to six figures, at any depth"""
    if isinstance(o, dict): return {k: R_(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [R_(v) for v in o]
    if isinstance(o, (bool, np.bool_)): return bool(o)
    return R(o) if isinstance(o, (float, np.floating)) else o
def result(o, checks=(), notes=()):
    C = [dict(R_(c), ok=bool(c['ok'])) for c in checks]; return dict(R_(o), **({'passed': all(c['ok'] for c in C), 'checks': C} if C else {}), notes=list(notes)+[NOTE])
row = lambda name, v, lim, ok, cl, unit: {'check': name, 'value': v, 'limit': lim, 'unit': unit, 'ok': ok, 'clause': cl}

# ------------------------------------------------------------------ materials
def materials(fck, age, cement):
    """Table 6.5, eq. 6.2, 6.3, 6.10 and Annexure A2.2"""
    fcm = fck+10; s = {'normal': .25, 'rapid': .20, 'slow': .38}[cement]; b = lambda t: math.exp(s*(1-math.sqrt(28/t))); hi = fck > 60; k = (90-.8*fck)/100; fctm = FCTM(fck); o = {'fcm_MPa': fcm, 'fctm_MPa': fctm, 'fctk_005_MPa': .7*fctm, 'fctk_095_MPa': 1.3*fctm, 'Ecm_GPa': ECM(fck)/1e3, 'fcd_MPa': FCD(fck), 'fcd_accidental_MPa': .67*fck/1.2,
        'eps_c1_permille': min(2.8, .653*fcm**.31), 'eps_c2_permille': 2+.085*max(0, .8*fck-50)**.53 if hi else 2.0, 'eps_cu2_permille': 2.6+35*k**4 if hi else 3.5, 'exponent_n': 1.4+23.4*k**4 if hi else 2.0, 'eps_c3_permille': 1.75+.55*(.8*fck-50)/40 if hi else 1.75, 'block_lambda': .8-(fck-60)/500 if hi else .8, 'block_eta': 1-(fck-60)/250 if hi else 1.0, 'stress_limit_rare_MPa': .48*fck, 'stress_limit_quasi_permanent_MPa': .36*fck}
    if age: o['at_age'] = {'days': age, 'beta_cc': b(age), 'fcm_MPa': b(age)*fcm, 'fctm_MPa': b(age)**(1 if age < 28 else 2/3)*fctm, 'Ecm_GPa': (b(age))**.3*ECM(fck)/1e3}
    return result(o, notes=['Table 6.5, eq. 6.2, 6.3, 6.10, Annexure A2.2 and A2.9.'])

def ecd0(fck, RH):
    """Table 6.8, times 1e6"""
    F, H = [25, 50, 75, 95], [20, 50, 80]; T = [[620, 535, 300], [480, 420, 240], [380, 330, 190], [300, 260, 150]]; return float(np.interp(fck, F, [np.interp(RH, H, r) for r in T]))
def creep_shrinkage(fck, area, perimeter, humidity, curing_end, loading_age, ages, cement, Ec, kh, cement_table=True):
    """Clauses 6.4.2.6, 6.4.2.7 and Annexure A2.5"""
    ages = sorted(set(ages)); fcm = fck+10; h0 = 2000*area/perimeter; ind = h0
    if min(ages) <= 0: raise MidasError('Ages are in days and larger than 0.')
    kh = kh or float(np.interp(h0, [100, 200, 300, 500], [1, .85, .75, .70])); eca = float(np.interp(fck, [30, 35, 45, 50, 60, 65], [35, 45, 65, 75, 95, 105])); e0 = ecd0(fck, humidity); bas = lambda t: 1-math.exp(-.2*math.sqrt(t)); bds = lambda t: 0 if t <= curing_end else (t-curing_end)/(t-curing_end+.04*math.sqrt(ind**3))
    a1, a2, a3 = (43.75/fcm)**.7, (43.75/fcm)**.2, (43.75/fcm)**.5; f = (1-humidity/100)/(.1*ind**(1/3)); hi = fcm > 45; pRH = (1+f*a1)*a2 if hi else 1+f; bf = 18.78/math.sqrt(fcm); al = {'slow': -1, 'normal': 0, 'rapid': 1}[cement]; t0 = max(.5, loading_age*(9/(2+loading_age**1.2)+1)**al)
    bt = 1/(.1+t0**.2); bH = 1.5*(1+(.012*humidity)**18)*ind+250*(a3 if hi else 1); bH = min(bH, 1500*(a3 if hi else 1)); p0 = pRH*bf*bt; bc = lambda t: 0 if t <= loading_age else ((t-loading_age)/(bH+t-loading_age))**.3
    A = [(t, bas(t), bds(t), bc(t)) for t in ages]+[('infinity', 1, 1, 1)]; S = lambda q: eca*q[1]+kh*e0*q[2]
    o = {'notional_size_mm': h0, 'kh': kh, 'autogenous_total_1e6': eca, 'drying_unrestrained_1e6': e0, 'drying_total_1e6': kh*e0, 'shrinkage_total_1e6': eca+kh*e0,
         'creep': {'alpha_1': a1, 'alpha_2': a2, 'alpha_3': a3, 'phi_RH': pRH, 'beta_fcm': bf, 'beta_t0': bt, 'beta_H': bH, 'phi_0': p0},
         'at_ages': [{'days': t, 'beta_as': x, 'beta_ds': y, 'autogenous_1e6': eca*x, 'drying_1e6': kh*e0*y, 'shrinkage_1e6': eca*x+kh*e0*y, 'remaining_1e6': eca+kh*e0-eca*x-kh*e0*y, 'beta_c': z, 'creep_coefficient': p0*z} for t, x, y, z in A],
         'between_ages': [{'from': p[0], 'to': q[0], 'autogenous_1e6': eca*(q[1]-p[1]), 'drying_1e6': kh*e0*(q[2]-p[2]), 'shrinkage_1e6': S(q)-S(p), 'creep_strain_per_10MPa': 10/Ec*p0*(q[3]-p[3]) if Ec else None} for p, q in zip([(0, 0, 0, 0)]+A[:-1], A)]}
    return result(o, notes=['Tables 6.6 to 6.8, eq. 6.12 to 6.15, creep Annexure A2.5. Scatter of the real values: 20 to 30 %.']+(['Loading above 0.36 fcm needs non-linear creep (6.4.2.7).']))

# ------------------------------------------------------------------ bending
def block(fck):
    """Parabola-rectangle: mean stress / fcd and depth of the resultant / x"""
    m = materials(fck, None, 'normal'); n, e2, eu = m['exponent_n'], m['eps_c2_permille'], m['eps_cu2_permille']; a = e2/eu; b1 = 1-a+a*n/(n+1); return b1, ((1-a)**2/2+a*n/(n+1)*(1-a)+a**2*(1/2-1/(n+2)))/b1, eu/1e3
def flexure(b, d, fck, fyk, M, bar, cover_centroid):
    """Tension steel of a rectangular section, clause 8.2"""
    fcd, fyd = FCD(fck), FYD(fyk); b1, b2, eu = block(fck); B, D = b*1e3, d*1e3; xl = eu/(eu+fyd/2e5)*D; q = M*1e6/(b1*fcd*B); disc = D*D-4*b2*q
    x = (D-math.sqrt(disc))/(2*b2) if disc >= 0 else None; ok = x is not None and x <= xl; Ml = b1*fcd*B*xl*(D-b2*xl)/1e6; asmin = max(.26*FCTM(fck)/fyk, .0013)*B*D; o = {'beta_1': b1, 'beta_2': b2, 'fcd_MPa': fcd, 'neutral_axis_limit_mm': xl, 'moment_limit_kNm': Ml, 'least_steel_mm2': asmin}
    if not ok: return result(o, [row('Moment without compression steel', M, Ml, False, '8.2', 'kNm')], ['The section is too small without compression steel.'])
    z = D-b2*x; As = M*1e6/(fyd*z); o.update(neutral_axis_mm=x, lever_arm_mm=z, steel_mm2=As, steel_to_provide_mm2=max(As, asmin))
    if bar: o['spacing_mm'] = math.pi*bar**2/4*B/max(As, asmin)
    return result(o, [row('Moment without compression steel', M, Ml, True, '8.2', 'kNm')])
def biaxial(N, Mx, My, NRd, MRx, MRy, circular):
    """Eq. 8.3"""
    r = N/NRd; a = 2.0 if circular else float(np.interp(r, [.1, .7, 1], [1, 1.5, 2])); u = (abs(Mx)/MRx)**a+(abs(My)/MRy)**a
    return result({'NEd_over_NRd': r, 'alpha': a, 'use': u}, [row('Bending about both axes', u, 1.0, u <= 1, '8.3.2, eq. 8.3', '-')], ['MRx and MRy are the moment capacities under this axial force. irc_section_capacity gives them for any shape.'])

# ------------------------------------------------------------------ plates in their plane and shells
def membrane_(sx, sy, t, fck, fyk):
    fcd, fyd = FCD(fck), FYD(fyk); sw = sy > sx; a, b = (sy, sx) if sw else (sx, sy); T = abs(t); c = (a+b)/2; r = math.hypot((a-b)/2, t); o = {'principal_stresses_MPa': [c+r, c-r]}; lim = NU(fck)*fcd
    if b > 0 and a*b > T*T: o.update(ftd_x_MPa=0.0, ftd_y_MPa=0.0, concrete_MPa=c+r, concrete_limit_MPa=fcd, reinforcement_needed=False); return o, row('Concrete stress', c+r, fcd, c+r <= fcd, '9.4.1 (3)', 'MPa')
    if a <= T: fa, fb, s = T-a, T-b, 2*T
    else: fa, fb, s = 0.0, T*T/a-b, a*(1+(T/a)**2)
    fx, fy = (fb, fa) if sw else (fa, fb); o.update(ftd_x_MPa=fx, ftd_y_MPa=fy, rho_x=fx/fyd, rho_y=fy/fyd, concrete_MPa=s, concrete_limit_MPa=lim, reinforcement_needed=True); return o, row('Concrete stress', s, lim, s <= lim, '9.4.1 (5)', 'MPa')
def membrane(sigma_x, sigma_y, tau, thickness, fck, fyk):
    o, c = membrane_(sigma_x, sigma_y, tau, fck, fyk)
    if o['reinforcement_needed']: o['steel_x_mm2_per_m'], o['steel_y_mm2_per_m'] = o['rho_x']*thickness*1e6, o['rho_y']*thickness*1e6
    return result(o, [c], ['Clause 9.4.1. Compression is positive. Steel lies along x and y; the areas are for the whole thickness (both faces together).'])
def cracked_shell(s1, s2, s3, fck):
    """Eq. B1-1, tension positive"""
    fcm = fck+10; k = FCTM(fck)/fcm; m = (s1+s2+s3)/3; J2 = ((s1-s2)**2+(s2-s3)**2+(s3-s1)**2)/6; J3 = (s1-m)*(s2-m)*(s3-m); a, b = 1/(9*k**1.4), 1/(3.7*k**1.1); c1, c2 = 1/(.7*k**.9), 1-6.8*(k-.07)**2; c3 = max(-1, min(1, 1.5*math.sqrt(3)*J3/J2**1.5)) if J2 > 0 else 1
    l = c1*math.cos(math.acos(c2*c3)/3) if c3 >= 0 else c1*math.cos(math.pi/3-math.acos(-c2*c3)/3); p = a*J2/fcm**2+l*math.sqrt(J2)/fcm+b*(s1+s2+s3)/fcm-1
    return {'k': k, 'mean_stress': m, 'J2': J2, 'J3': J3, 'I1': s1+s2+s3, 'cos_3theta': c3, 'c1': c1, 'c2': c2, 'lambda': l, 'alpha': a, 'beta': b, 'phi': p, 'cracked': p > 0}
def shell(h, cover, bar_x, bar_y, spacing, fck, fyk, n, m, v, principal):
    """Annexure B-1: sandwich model, compression positive in n"""
    H, c = h*1e3, cover*1e3; t = 2*c+bar_x+bar_y; y = H/2-c-(bar_x+bar_y)/2; z = 2*y; tc = H-2*t
    if tc <= 0 or z <= 0: raise MidasError('The outer layers 2 x cover + bars = %.0f mm fill the thickness: the sandwich model does not fit.' % t)
    As = [math.pi*q*q/4*1e3/(spacing*1e3) for q in (bar_x, bar_y)]; o = {'layer_mm': t, 'inner_layer_mm': tc, 'lever_arm_mm': z, 'steel_each_face_mm2_per_m': As}; C = []; e = z/1e3
    for k, s in (('top', 1), ('bottom', -1)):
        N = [n[0]/2+s*m[0]/e, n[1]/2+s*m[1]/e, n[2]/2-s*m[2]/e]; q, r = membrane_(*[x/t for x in N], fck, fyk); q = dict({'n_x': N[0], 'n_y': N[1], 'n_xy': N[2], 'stresses_MPa': [x/t for x in N]}, **q); o[k] = q; r['check'] += ', '+k; C.append(r)
        if q['reinforcement_needed']: C += [row('Steel %s, %s' % (a, k), q['rho_'+a]*t*1e3, As[i], q['rho_'+a]*t*1e3 <= As[i], 'B1.13', 'mm2/m') for i, a in enumerate('xy')]
    v0 = math.hypot(*v); w = math.atan2(abs(v[1]), abs(v[0])) if v0 else 0; r = min(.02, (As[0]*math.cos(w)**2+As[1]*math.sin(w)**2)/(H*1e3)); K = min(2, 1+math.sqrt(200/tc)); vr = max(.12*K*(80*r*fck)**.33, .031*K**1.5*math.sqrt(fck))*tc
    o.update(principal_shear_kN_per_m=v0, tan_phi=math.tan(w), shear_resistance_kN_per_m=vr, shear_term_without_minimum_kN_per_m=.12*K*(80*r*fck)**.33*tc); C.append(row('Shear without links', v0, vr, v0 <= vr, 'B1.10, 10.3.2', 'kN/m'))
    if principal: o['cracking'] = cracked_shell(*principal, fck)
    return result(o, C, ['Annexure B-1 (informative). Top is the face that a positive moment compresses. Shear is checked on the inner layer alone, which is on the safe side.'])

# ------------------------------------------------------------------ shear
def acw(scp, fcd): r = scp/fcd; return 1.0 if r <= 0 else 1+r if r <= .25 else 1.25 if r <= .5 else max(0, 2.5*(1-r))
KD = {'steel_grouted': (0, .5), 'plastic_grouted': (.5, .8), 'ungrouted': (1.0, 1.2)}
def nominal_web(b, ducts):
    """bw,nom of 10.3.3.3 (5) as changed by Amendment 1: ducts at one level = (diameter m, number, kind)"""
    B = b*1e3; o = 0
    for q in ducts: D = q['diameter']*1e3; o += KD[q['kind']][0 if D < B/8 else 1]*D*q.get('number', 1)
    if o >= B: raise MidasError('The ducts take the whole web.')
    return (B-o)/1e3
def shear(b, d, fck, fyk, V, As, N_stress, z, spacing, fywk, uncracked, ducts=()):
    """10.3.2 and 10.3.3"""
    BN = nominal_web(b, ducts)*1e3 if ducts else b*1e3; B, D = b*1e3, d*1e3; fcd = FCD(min(fck, 60)); f = min(fck, 60); K = min(2, 1+math.sqrt(200/D)); rho = min(.02, As/(B*D)); sc = min(max(N_stress, 0), .2*fcd); vm = .031*K**1.5*math.sqrt(f); VC = (.12*K*(80*rho*f)**.33+.15*sc)*B*D/1e3; VN = (vm+.15*sc)*B*D/1e3; Z = z*1e3 if z else .9*D; a = acw(N_stress, fcd); nu = NU(fck); fw = FYWD(fywk or fyk)
    VM = lambda c: a*BN*Z*nu*fcd/(c+1/c)/1e3; o = {'K': K, 'rho_l': rho, 'VRdc_formula_kN': VC, 'VRdc_minimum_kN': VN, 'VRdc_kN': max(VC, VN), 'nu': nu, 'alpha_cw': a, 'stress_MPa': V*1e3/(B*Z), 'VRdmax_45_kN': VM(1), 'VRdmax_21.8_kN': VM(2.5), 'stress_max_45_MPa': VM(1)*1e3/(B*Z), 'stress_max_21.8_MPa': VM(2.5)*1e3/(B*Z)}
    if ducts: o['nominal_web_mm'] = BN
    C = []; rmin = .072*math.sqrt(fck)/(fywk or fyk); o['least_links_mm2_per_mm'] = rmin*B
    if uncracked:                                                         # eq. 10.4 for prestressed webs that stay uncracked
        q = uncracked; ft = .7*FCTM(f)/1.5; sp = N_stress; VU = q['I']*b/q['S']*math.sqrt(ft**2+q.get('k', 1)*sp*ft)*1e3; o['uncracked'] = {'fctd_MPa': ft, 'I_b_over_S_m2': q['I']*b/q['S'], 'VRdc_kN': VU, 'links_needed': V > VU}
    if V <= o['VRdc_kN']: C.append(row('Shear without links', V, o['VRdc_kN'], True, '10.3.2, eq. 10.1', 'kN')); o['links_needed'] = False; o['minimum_links_only'] = True
    else:
        r = 2*V/VM(1)/2; cot = 2.5 if V <= VM(2.5) else (1/r+math.sqrt(max(0, 1/r**2-1))) if r <= 1 else 1.0; need = V*1e3/(Z*fw*cot); o.update(links_needed=True, cot_theta=cot, theta_deg=math.degrees(math.atan(1/cot)), links_mm2_per_mm=need, links_to_provide_mm2_per_mm=max(need, rmin*B), links_max_mm2_per_mm=.5*a*nu*fcd*BN/fw, extra_tension_kN=.5*V*cot, extra_tension_steel_mm2=.5*V*cot*1e3/FYD(fyk))
        C.append(row('Shear, concrete struts', V, VM(1), V <= VM(1), '10.3.3.2, eq. 10.8', 'kN'))
        if spacing: o['area_per_spacing_mm2'] = max(need, rmin*B)*spacing*1e3
    return result(o, C, ['fywd = %.1f MPa (fyk / 1.15, fyk up to 500, eq. 10.7). Least links by eq. 10.20.' % fw]+(['Struts with the web of %.0f mm less the ducts (10.3.3.3 (5), Amendment 1).' % BN] if ducts else []))
SURFACE = {'very_smooth': .5, 'smooth': .6, 'rough': .7, 'indented': .9}
def interface(V, z, b, beta, surface, fck, fyk, As, sigma_n, angle):
    """10.3.4 with the lower concrete grade"""
    v = beta*V/(z*b)/1e3; mu = SURFACE[surface]; r = As/(b*1e6); a = math.radians(angle); fcd = FCD(fck); lim = .5*NU(fck)*fcd; sn = min(sigma_n, .6*fcd); vr = min(mu*sn+r*FYD(fyk)*(mu*math.sin(a)+math.cos(a)), lim); need = max(0, (v-mu*sn)/(FYD(fyk)*(mu*math.sin(a)+math.cos(a))))
    return result({'stress_MPa': v, 'resistance_MPa': vr, 'limit_of_concrete_MPa': lim, 'mu': mu, 'steel_needed_mm2_per_m': max(need, .0015)*b*1e6}, [row('Interface shear', v, vr, v <= vr, '10.3.4, eq. 10.21', 'MPa'), row('Least steel across the joint', r*100, .15, r >= .0015, '10.3.4', '%, at least')])
def flange_shear(dF, dx, hf, fck, fyk, compression, cot, transverse):
    """10.3.5"""
    v = dF/(hf*dx)/1e3; top = 2.0 if compression else 1.25; c = min(cot or top, top); fcd = FCD(fck); vm = NU(fck)*fcd*c/(1+c*c); ft = .7*FCTM(fck)/1.5; As = v*hf*1e6/(FYD(fyk)*c)
    if v > vm: c = max(1, next((q/100 for q in range(int(c*100), 99, -1) if NU(fck)*fcd*(q/100)/(1+(q/100)**2) >= v), 1)); vm = NU(fck)*fcd*c/(1+c*c); As = v*hf*1e6/(FYD(fyk)*c)
    return result({'stress_MPa': v, 'cot_theta': c, 'steel_needed_mm2_per_m': As if v > .4*ft else 0.0, 'no_extra_steel_below_MPa': .4*ft, 'with_transverse_bending_mm2_per_m': max(As, As/2+transverse)}, [row('Struts in the flange', v, vm, v <= vm, '10.3.5 (2)', 'MPa')])

def punching(c1, c2, d, V, M, fck, rho_x, rho_y, pressure, distances, sigma_cp, position='inside'):
    """10.4: rectangular column c1 (along the eccentricity) x c2, or a circle with c2 = 0. pressure = net upward soil pressure"""
    D = d*1e3; K = min(2, 1+math.sqrt(200/D)); r = min(.02, math.sqrt(rho_x*rho_y)); vm = .031*K**1.5*math.sqrt(fck); base = .12*K*(80*r*fck)**(1/3)+.1*sigma_cp; e = M/V if V else 0; circ = not c2; C, S = [], []
    k = .6 if circ else float(np.interp(c1/c2, [.5, 1, 2, 3], [.45, .6, .7, .8])); vmax = .5*NU(fck)*FCD(fck)
    def at(a):
        if circ: u = math.pi*(c1+2*a); A = math.pi*(c1+2*a)**2/4; W = (c1+2*a)**2
        else: u = 2*(c1+c2)+2*math.pi*a; A = c1*c2+2*a*(c1+c2)+math.pi*a*a; W = c1*c1/2+c1*c2+2*c2*a+4*a*a+math.pi*a*c1
        dV = A*pressure if a > 0 else 0; Vr = max(0, V-dV); f = 1+k*M*u/(Vr*W) if Vr and M else 1; return u, A, W, dV, Vr, f, f*Vr/(u*D)
    u, A, W, dV, Vr, f, v = at(0); C.append(row('At the face of the column', v, vmax, v <= vmax, '10.4.6, eq. 10.43', 'MPa')); o = {'K': K, 'rho': r, 'k': k, 'vmin_MPa': vm, 'face': {'perimeter_m': u, 'W_m2': W, 'stress_MPa': v, 'limit_MPa': vmax}}
    for a in distances or ([2*d] if not pressure else [2*d*i/20 for i in range(5, 21)]):
        if a > 2*d+1e-9 or a <= 0: raise MidasError('Control perimeters lie between the column and 2 d (10.4.5).')
        u, A, W, dV, Vr, f, v = at(a); q = 2*d/a if pressure else 1; vr = max(base, vm+.1*sigma_cp)*q; S.append({'distance_m': a, 'perimeter_m': u, 'area_inside_m2': A, 'W_m2': W, 'soil_relief_kN': dV, 'net_force_kN': Vr, 'beta': f, 'stress_MPa': v, 'resistance_MPa': vr, 'use': v/vr})
    w = max(S, key=lambda s: s['use']); C.append(row('Punching at %.3f m from the column' % w['distance_m'], w['stress_MPa'], w['resistance_MPa'], w['use'] <= 1, '10.4.5, eq. 10.40' if pressure else '10.4.4, eq. 10.33', 'MPa')); o['perimeters'] = S if distances else [w]
    return result(o, C, ['Inner column. W is the integral of eq. 10.26 for the perimeter at each distance.']+([] if w['use'] <= 1 else ['Avoid punching steel: make the slab thicker or give more bending steel (10.4.6).']))

def st_venant(b, t):
    """k in I = k b t3 (b >= t)"""
    b, t = max(b, t), min(b, t); return 1/3*(1-192*t/(math.pi**5*b)*sum(math.tanh(n*math.pi*b/(2*t))/n**5 for n in range(1, 40, 2)))
def torsion(T, fck, fyk, parts, hollow, axis, cot, V, VRdmax, N_stress):
    """10.5.2: a closed box, or an open section split into rectangles"""
    fcd = FCD(fck); fyd = FYD(fyk); a = acw(N_stress, fcd); C, o = [], {'parts': []}; nu = NU(fck)
    if hollow: L = [('box', T, hollow['Ak'], hollow['uk'], hollow['t'])]
    else:
        I = [(p.get('share', 1))*st_venant(p['b'], p['h'])*max(p['b'], p['h'])*min(p['b'], p['h'])**3 for p in parts]; L = []
        for p, i in zip(parts, I):
            b, h = p['b'], p['h']; t = max(b*h/(2*(b+h)), 2*axis); t = min(t, min(b, h)/2*.999); L.append((p['name'], T*i/sum(I), (b-t)*(h-t), 2*(b+h-2*t), t))
        o['torsion_constant_m4'] = sum(I)
    for i, (n, Ti, Ak, uk, t) in enumerate(L):
        TR = 2*nu*a*fcd*Ak*t*cot/(1+cot*cot)*1e3; u = Ti/TR+(V/VRdmax if V and VRdmax and hollow else 0); q = {'part': n, 'T_kNm': Ti, 'Ak_m2': Ak, 'wall_m': t, 'wall_stress_MPa': Ti/(2*Ak*t)/1e3, 'links_one_leg_mm2_per_mm': Ti*1e3/(2*Ak*1e6*FYWD(fyk)*cot)*1e3, 'long_steel_mm2_per_mm': Ti*1e6/(2*Ak*1e6*fyd)*cot, 'long_steel_total_mm2': Ti*1e6*cot*uk*1e3/(2*Ak*1e6*fyd), 'TRdmax_kNm': TR}
        if not hollow: q.update(torsion_constant_m4=I[i], k=st_venant(parts[i]['b'], parts[i]['h']))
        o['parts'].append(q); C.append(row('Struts, '+n, u, 1.0, u <= 1, '10.5.2.1, eq. 10.47', '-'))
    return result(o, C, ['Links: area of one leg of closed links, in addition to those for shear. Long steel is spread along the walls, in addition to that for bending. Use the same strut angle as for shear.']+([] if hollow else ['A share of 0.5 is right for a deck slab that also spans across.']))

# ------------------------------------------------------------------ slender columns, thin beams
def column(length, area, inertia, Ecm, fck, fyk, As, N, end_1, end_2, braced, le, creep_ef, moment_ratio, d, i_steel, h, M0, c, n_bal, use_kr):
    """11.2 and 11.3.2. end = rotation for a unit moment in rad/kNm, 0 = fixed, None = free or pinned"""
    E = (Ecm or ECM(fck)/1e3)*1e6; EI = E*inertia; o = {'EI_kNm2': EI}
    if le is None:
        k = [None if x is None else max(.1, x*EI/length) for x in (end_1, end_2)]; o['k1'], o['k2'] = k; q = lambda x: 1.0 if x is None else x/(1+x); g = lambda x: 1.0 if x is None else x/(.45+x); a, b = k
        if braced: f = .5*math.sqrt((1+g(a))*(1+g(b)))
        else:
            if a is None and b is None: raise MidasError('A column that can sway needs one end that holds the rotation.')
            s = 10*(a if b is None else b if a is None else a*b/(a+b)); o['factor_a'], o['factor_b'] = math.sqrt(1+s), (1+q(a))*(1+q(b)); f = max(o['factor_a'], o['factor_b'])
        le = f*length; o['le_over_l'] = f
    fcd, fyd = FCD(fck), FYD(fyk); i = math.sqrt(inertia/area); lam = le/i; w = As*fyd/(area*1e6*fcd); n = N/(area*fcd*1e3); A = 1/(1+.2*creep_ef); B = math.sqrt(1+2*w); C_ = 1.7-(1 if moment_ratio is None or not braced else moment_ratio); ll = 20*A*B*C_/math.sqrt(n); second = lam > ll
    o.update(effective_length_m=le, radius_of_gyration_m=i, slenderness=lam, omega=w, n=n, A=A, B=B, C=C_, slenderness_limit=ll, second_order_needed=second); ei = min(50, 15+length*1e3/800)/1e3; o['imperfection_m'] = ei; o['M_imperfection_kNm'] = N*ei
    if d or i_steel:
        dd = (h/2+i_steel) if i_steel else d; ey = fyd/2e5; r0 = ey/(.45*dd); nu = 1+w; kr = min(1, (nu-n)/(nu-n_bal)) if use_kr else 1.0; b = .35+fck/200-lam/150; kf = max(1, 1+b*creep_ef); r = kr*kf*r0; e2 = r*le**2/c; o.update(effective_depth_m=dd, curvature_0_per_m=r0, nu=nu, kr=kr, beta=b, k_phi=kf, curvature_per_m=r, e2_m=e2, M2_kNm=N*e2, M_design_kNm=(M0 or 0)+N*ei+(N*e2 if second else 0))
    return result(o, notes=['11.2.1, 11.2.2, 11.3.2. M_design = first order + imperfection + second order; use it in irc_section_capacity.', 'Fully fixed ends count with k = 0.1. The stiffness of the ends should include cracking.'])
def thin_beam(length, b, h, persistent):
    """11.4.1 and 11.4.2"""
    k, m = (50, 2.5) if persistent else (70, 3.5); q = k/(h/b)**(1/3); s = min(60*b, 250*b*b/h)
    return result({'l_over_b': length/b, 'limit_l_over_b': q, 'h_over_b': h/b, 'imperfection_l_300_m': length/300, 'limits_between_restraints_m': [60*b, 250*b*b/h]}, [row('l / b', length/b, q, length/b <= q, '11.4.1, eq. 11.12' if persistent else '11.4.1, eq. 11.13', '-'), row('h / b', h/b, m, h/b <= m, '11.4.1', '-'), row('Distance between lateral restraints', length, s, length <= s, '11.4.2', 'm')], ['A prestressed girder that is lifted or launched also needs a check with its axial force and an imperfection of l / 300.'])

# ------------------------------------------------------------------ service
def service(b, h, d, As, fck, M, phi, permanent, bar, cover, spacing, Ecm, fct, limit, kt=.5):
    """12.2 and 12.3.4 for a rectangle"""
    B, H, D = b*1e3, h*1e3, d*1e3; E = (Ecm or ECM(fck)/1e3)*1e3; ft = fct or FCTM(fck); o = {'Ecm_MPa': E, 'fctm_MPa': ft, 'uncracked_stress_MPa': M*1e6/(B*H*H/6), 'cracked': M*1e6/(B*H*H/6) > ft}; C = []; s = {}
    for k, e in (('short_term', E), ('long_term', E/(1+phi*permanent))):
        n = 2e5/e; x, I = cracked(B, B, H, D, As, n); s[k] = o[k] = {'Ec_eff_MPa': e, 'neutral_axis_mm': x, 'I_cracked_1e6mm4': I/1e6, 'concrete_MPa': M*1e6*x/I, 'steel_MPa': n*M*1e6*(D-x)/I}
    w = lambda ss: max((ss-kt*ft/r*(1+ae*r))/2e5, .6*ss/2e5); x = o['long_term']['neutral_axis_mm']; hc = min(2.5*(H-D), (H-x)/3, H/2); r = As/(B*hc); c = min(cover*1e3, 50); ae = 2e5/E; near = (spacing or 0)*1e3 <= 5*(c+bar/2); sr = 3.4*c+.17*bar/r if near else 1.3*(H-x); e = w(o['long_term']['steel_MPa']); wk = sr*e
    lo, hi = 0, 1000
    for _ in range(60): g = (lo+hi)/2; lo, hi = (g, hi) if sr*w(g) < limit else (lo, g)
    o['crack'] = {'hc_ef_mm': hc, 'rho_p_eff': r, 'spacing_mm': sr, 'strain_1e3': e*1e3, 'width_mm': wk, 'steel_stress_for_limit_MPa': lo}
    cs = max(s['short_term']['concrete_MPa'], s['long_term']['concrete_MPa']); ss = max(s['short_term']['steel_MPa'], s['long_term']['steel_MPa'])
    return result(o, [row('Crack width', wk, limit, wk <= limit, '12.3.4', 'mm')]+[row('Concrete stress, quasi-permanent limit', cs, .36*fck, cs <= .36*fck, '12.2.1', 'MPa'), row('Concrete stress, rare limit', cs, .48*fck, cs <= .48*fck, '12.2.1', 'MPa')], ['Tension in the concrete is left out for the stresses. The cover counts with at most 50 mm (12.3.4).'])
def least_crack_steel(fck, b, h_tension, h, sigma_s, tension, sigma_c, fct):
    """12.3.3, eq. 12.1 and 12.2"""
    ft = fct or FCTM(fck); H = h*1e3; k = float(np.interp(H, [300, 800], [1, .65])); hs = min(H, 1000); k1 = 1.5 if sigma_c >= 0 else 2*hs/(3*H); kc = 1.0 if tension else min(1, max(0, .4*(1-sigma_c/(k1*(H/hs)*ft)))); A = b*h_tension*1e6
    return result({'fct_eff_MPa': ft, 'k': k, 'kc': kc, 'Act_mm2': A, 'steel_mm2': kc*k*ft*A/sigma_s}, notes=['12.3.3. For cracking by restrained shrinkage take fct,eff not below 2.9 MPa.'])
def partial_prestress(b, h, dp, Ap, stress, fck, M, Ecm, Ep, fct):
    """Bonded tendon in a rectangle, stress = effective prestress before the outside moment; concrete carries tension up to fct (0 = none)"""
    B, H, D = b*1e3, h*1e3, dp*1e3; E = (Ecm or ECM(fck)/1e3)*1e3; P = Ap*stress; e = D-H/2; A, I = B*H, B*H**3/12; sig = lambda y, m: P/A+(P*e-m)*(y-H/2)/I; T = lambda y: P/A+P*e*(y-H/2)/I
    dec = stress/Ep+T(D)/E; Fd = dec*Ep*Ap; o = {'transfer': {'force_kN': P/1e3, 'top_MPa': T(0), 'bottom_MPa': T(H), 'steel_strain_1e3': stress/Ep*1e3, 'concrete_strain_at_steel_1e3': T(D)/E*1e3}}
    # zero stress at the steel: linear strain through zero at D, force = Fd
    st = Fd/(B*(D-(H-D)**2/D)/2); sb = -st*(H-D)/D; Cc, Ct = st*B*D/2, sb*B*(H-D)/2; Md = Cc*(D-D/3)-abs(Ct)*0+abs(Ct)*((H-D)*2/3); o['decompression'] = {'steel_force_kN': Fd/1e3, 'top_MPa': st, 'bottom_MPa': sb, 'top_strain_1e4': st/E*1e4, 'compression_kN': Cc/1e3, 'tension_kN': Ct/1e3, 'moment_kNm': Md/1e6}
    if fct:
        dm = (fct+sb)*B*H*H/6; o['at_tension_limit'] = {'extra_moment_kNm': dm/1e6, 'moment_kNm': (Md+dm)/1e6, 'top_MPa': st+fct+sb}
    if M:
        def forces(x, k):                                              # x = depth of zero strain, k = curvature
            top = E*k*x; t = min(H-x, fct/(E*k)) if fct else 0; F = Ap*Ep*(dec+k*(D-x)); C, Tn = top*B*x/2, E*k*t*B*t/2; return C, Tn, F, t, top
        def curv(x):
            lo, hi = 1e-12, 1e-3
            for _ in range(200):
                m = math.sqrt(lo*hi); C, Tn, F, t, top = forces(x, m); lo, hi = (m, hi) if C-Tn-F < 0 else (lo, m)
            return m
        mom = lambda x: (lambda q: (q[1]*(x+2*q[3]/3-x/3)+q[2]*(D-x/3))/1e6)(forces(x, curv(x))); lo, hi = .02*H, H*.9999
        if M*1.0 < mom(hi): o['state'] = 'No crack: use the uncracked stresses'; o['with_moment'] = {'top_MPa': sig(0, M*1e6), 'bottom_MPa': sig(H, M*1e6)}
        else:
            for _ in range(100):
                x = (lo+hi)/2; lo, hi = (x, hi) if mom(x) > M else (lo, x)
            k = curv(x); C, Tn, F, t, top = forces(x, k); ds = k*(D-x)*Ep; o['state'] = 'cracked' if t < H-x-1e-6 else 'not cracked'; o['with_moment'] = {'zero_stress_depth_mm': x, 'uncracked_depth_mm': x+t, 'top_MPa': top, 'top_strain_1e4': top/E*1e4, 'steel_strain_1e3': (dec+k*(D-x))*1e3, 'steel_force_kN': F/1e3, 'steel_stress_rise_MPa': ds, 'compression_kN': C/1e3, 'tension_in_concrete_kN': Tn/1e3}
    return result(o, notes=['Elastic, plane strains. The steel stress rise is counted from zero stress in the concrete at the tendon; compare it with 12.3.6 (5).'])

# ------------------------------------------------------------------ anchorages, end blocks, ductile detailing
def end_block(P, plate, block_h, block_b, fck_transfer, steel_stress, factor, spalling, gamma_p):
    """13.5.1 and Table 13.1; compression by EN 1992-2 Annex J as in IRC:SP:105"""
    T = lambda r: float(np.interp(r, [.3, .4, .5, .6, .7], [.26, .23, .19, .16, .12])); o = {'mean_stress_MPa': P/(block_h*block_b)/1e3, 'stress_limit_MPa': .6*.8*fck_transfer}; C = [row('Compression behind the anchorage', o['mean_stress_MPa'], o['stress_limit_MPa'], o['mean_stress_MPa'] <= o['stress_limit_MPa'], 'EN 1992-2 Annex J', 'MPa')]
    for n, y in (('vertical', block_h), ('across', block_b)): r = plate/y; f = factor or T(r); F = f*P*gamma_p; o[n] = {'Ypo_over_Yo': r, 'Fbst_over_P': f, 'bursting_force_kN': F, 'steel_mm2': F*1e3/steel_stress, 'zone_from_face_m': [.1*y, y]}
    o['spalling'] = {'force_kN': spalling*P*gamma_p, 'steel_mm2': spalling*P*gamma_p*1e3/steel_stress}
    return result(o, C, ['Table 13.1 ends at ratios of 0.3 and 0.7; outside it the end value is used. The steel stress should not exceed 0.87 fyk, and 200 MPa (strain 0.001) with less than 50 mm cover. For embedded anchorages the maker\'s spiral and spacing govern (13.5.1.2).'])
def confinement(shape, b, h, N, fck, fyk, rho_l, cover, tie, spacing, legs_b, legs_h, core, bar_l):
    """17.2.1. For a rectangle b x h: legs_b = area of ties along b"""
    fcd, fyd = FCD(fck), FYD(fyk); a = math.pi*tie**2/4; C = []; S = spacing*1e3
    if shape == 'circle': Ac = math.pi*b*b/4; Db = b-2*cover; Acc = math.pi*Db**2/4; Dsp = core or Db-tie/1e3
    else: Ac = b*h; B, H_ = b-2*cover, h-2*cover; Acc = B*H_
    eta = N/(Ac*fck*1e3); need = eta > .064; req = .37*Ac/Acc*eta+.13*fyd/fcd*(rho_l-.01); req = max(req, 0); o = {'eta_k': eta, 'confinement_needed': need, 'Ac_m2': Ac, 'Acc_m2': Acc, 'omega_required_formula': req}
    if shape == 'circle':
        lim = max(1.4*req, .18); r = 4*a/(Dsp*1e3*S); w = r*fyd/fcd; o.update(rho_w=r, omega_wd=w, omega_least=lim, omega_formula_circle=1.4*req, rho_w_needed=lim*fcd/fyd, hoop_area_needed_mm2=lim*fcd/fyd*Dsp*1e3*S/4); o['hoop_diameter_needed_mm'] = math.sqrt(4*o['hoop_area_needed_mm2']/math.pi); C.append(row('Hoops', w, lim, w >= lim, '17.2.1.2, eq. 17.7', '-, at least')); small = Dsp
    else:
        lim = max(req, .12); small = min(B, H_)-tie/1e3; o['omega_least'] = lim
        for n, A, y in (('across b', legs_b*a, B), ('across h', legs_h*a, H_)):
            r = A/(S*y*1e3); w = r*fyd/fcd; o[n] = {'Asw_mm2': A, 'core_m': y, 'rho_w': r, 'omega_wd': w}; C.append(row('Ties '+n, w, lim, w >= lim, '17.2.1.2, eq. 17.5', '-, at least'))
    s = small*1e3/5; C.append(row('Spacing along the pier, 1/5 of the core', S, s, S <= s, '17.2.1.3', 'mm'))
    if bar_l: C.append(row('Spacing along the pier, 5 bar diameters', S, 5*bar_l, S <= 5*bar_l, '17.2.1.3', 'mm'))
    return result(o, C, ['Clause 17.2.1 for zones III to V with R above 1. Length of the hinge zone: 17.2.1.4.'])
def anchorage(fck, fyk, bar, good, As_ratio, bent, compression, lapped, epoxy):
    """15.2.3 to 15.2.5"""
    ft = .7*FCTM(min(fck, 60))/1.5; f = 2.25*ft*(1 if good else .7)*(1 if bar <= 32 else (132-bar)/100)*(.8 if epoxy else 1); lb = bar/4*FYD(fyk)/f; mn = max((.6 if compression else .3)*lb, 10*bar, 100); a = .7 if bent and not compression else 1; ln = max(a*lb*As_ratio, mn); a1 = float(np.interp(lapped, [25, 33, 50], [1, 1.15, 1.4])) if lapped <= 50 else 1.5; ls = max(ln*a1, .3*a1*lb, 15*bar, 200)
    return result({'fbd_MPa': f, 'lb_mm': lb, 'k': lb/bar, 'anchorage_mm': ln, 'lap_factor': a1, 'lap_mm': ls}, notes=['15.2.3 to 15.2.5. Table 15.3 of the code is rounded; compare.'])

# ------------------------------------------------------------------ fatigue, Annexure A-8 (Amendments 1, 4 and 6)
LS1 = {'bars': (.95, 1.3, 1.18, 1.25, 1.18, 1.1, 1.25), 'curved_tendons_steel_duct': (1.05, 1.4, 1.35, 1.4, 1.35, 1.25, 1.45), 'splices': (1.35, 1.7, 1.72, 1.78, 1.72, None, None), 'links': (1.18, 1.25, 1.18, 1.25, 1.2, 1.1, 1.25)}
SN = {'bars': (5, 9, None), 'welded_bars': (3, 5, 50), 'links': (5, 9, None), 'strand_pretensioned': (5, 9, 185), 'tendon_plastic_duct': (5, 10, 150), 'tendon_curved_steel_duct': (5, 7, 120), 'tendon_splice': (5, 5, 80)}
ROW = {'bars': 'bars', 'welded_bars': 'splices', 'links': 'links', 'strand_pretensioned': 'bars', 'tendon_plastic_duct': 'bars', 'tendon_curved_steel_duct': 'curved_tendons_steel_duct', 'tendon_splice': 'splices'}
def fatigue(steel, rng, place, length, passages, years, bar, mandrel, joint, frequent, As, Ap, bar_p, bond):
    """Method I with the frequent combination, method II with the fatigue load train"""
    C, o, n = [], {}, []
    if frequent is not None:
        if steel not in ('bars', 'welded_bars'): raise MidasError('Method I is only for reinforcing bars (A8.2).')
        lim = 100 if steel == 'bars' else 35; C.append(row('Method I: stress range in the frequent combination', frequent, lim, frequent <= lim, 'A8.2', 'MPa'))
    if rng is not None:
        k1, k2, R = SN[steel]; r = LS1[ROW[steel]]
        if R is None: R = float(np.interp(bar, [16, 40], [210, 160]))
        if mandrel and steel in ('bars', 'links') and mandrel < 25*bar: R *= .35+.026*mandrel/bar
        if place == 'inner_support': l1, f = float(np.interp(length, [10, 90], r[:2])), 1.75
        elif place == 'continuous_span': l1, f = float(np.interp(length, [10, 90], r[2:4])), 1.40
        elif place == 'simple_span': l1, f = r[4], 1.40
        else:
            if r[5] is None: raise MidasError('Table A8.1 gives no value for splices in a deck slab.')
            l1, f = float(np.interp(length, [2, 9], r[5:7])), 1.40
        l2 = (passages/2.0)**(1/k2); l3 = (years/100)**(1/k2); l4 = 1.025; j = max(1.0, 1.3*(1-joint/26)) if joint is not None and joint < 6 else 1.0; ls = l1*l2*l3*l4; eta = 1.0
        if Ap:
            if steel not in ('bars', 'welded_bars'): raise MidasError('The bond factor of A8.5 raises the stress of the reinforcing bars only.')
            eta = (As+Ap)/(As+Ap*math.sqrt(bond*bar/bar_p))
        eq = ls*f*j*rng*eta; lim = R/1.15; o.update(axle_factor=f, lambda_s1=l1, lambda_s2=l2, lambda_s3=l3, lambda_s4=l4, lambda_s=ls, joint_factor=j, bond_factor=eta, equivalent_range_MPa=eq, resistance_at_N_MPa=R); C.append(row('Method II: damage equivalent stress range', eq, lim, eq <= lim, 'A8.3, eq. A8.2', 'MPa'))
        n.append('stress_range = largest less smallest steel stress of the fatigue load train of IRC:6 cl. 204.6 with its 40 %% impact (so no further impact factor: Amendment 4), in DL + SIDL + 1.2 surfacing + 0.9 prestress + train + 0.5 temperature. The factor %.2f on the axle loads is put on here.' % (1.75 if place == 'inner_support' else 1.40))
    if not C: raise MidasError('Give frequent_stress_range (method I) or stress_range (method II).')
    return result(o, C, n+['No fatigue check is needed for bars with less than 300 MPa in the rare combination (not for cantilever slabs), nor where the concrete stays pressed under the frequent combination, nor on rural roads (A8.1, IRC:6 cl. 204.6).'])

# ------------------------------------------------------------------ slender precast girders, 11.4
def stability(length, width, depth, supports_restrained_at, transient):
    b, h, L = width, depth, supports_restrained_at or length; a, c = (70, 3.5) if transient else (50, 2.5); lim = a/(h/b)**(1/3); s = min(60*b, 250*b*b/h)
    return result({'l0t_m': L, 'l0t_over_b': L/b, 'h_over_b': h/b, 'lateral_imperfection_m': L/300, 'largest_distance_of_restraints_m': s}, [row('Slenderness l0t / b', L/b, lim, L/b <= lim, '11.4.1', '-'), row('Depth / width of the pressed flange', h/b, c, h/b <= c, '11.4.1', '-')], ['b = width of the compression flange, h = depth in the middle of l0t = distance between restraints against twisting. When a limit is not met, second order effects of the tilted girder with an imperfection l / 300 must be checked, or the girder needs bracing before it is let go.'])
