"""RC section check to IRC:112-2020 (rectangle or T, one layer group of tension steel). Bending, shear, stresses, crack width, least steel. MPa and mm inside."""
import math
from core import *
FCTM = lambda f: .259*f**(2/3) if f <= 60 else 2.27*math.log(1+(f+10)/12.5)
ECM = lambda f: 22000*((f+10)/12.5)**.3
class Bars(Strict): diameter: Annotated[int, Field(ge=6, le=50, description='mm')]; number: Annotated[float, Field(gt=0, description='Bars in the width of the section; for a slab per width b')]
class RcSection(Strict):
    b: Annotated[float, Field(gt=0, description='Web width in m; for a slab 1.0')]; h: Annotated[float, Field(gt=0, le=10, description='m')]; bf: Annotated[Optional[float], Field(gt=0, description='Effective width of the compression flange, m')] = None; hf: Annotated[Optional[float], Field(gt=0, description='Flange thickness, m')] = None
    fck: Annotated[int, Field(ge=20, le=60, description='MPa')]; fyk: Annotated[int, Field(ge=415, le=600)]; bars: Annotated[list[Bars], Field(min_length=1, description='Tension steel')]; centroid: Annotated[float, Field(gt=0, description='From the tension face to the centre of the tension steel, m')]; cover: Annotated[float, Field(gt=0, le=.15, description='Clear cover to the tension bars, m')]
    stirrup_diameter: Annotated[int, Field(ge=0, le=32, description='mm; 0 = none')] = 0; stirrup_legs: Annotated[float, Field(ge=0)] = 0; stirrup_spacing: Annotated[Optional[float], Field(gt=0, description='m')] = None
class RcForces(Strict):
    name: str = ''; M_uls: Annotated[float, Field(ge=0, description='kNm, basic combination, without sign')]; V_uls: Annotated[float, Field(ge=0, description='kN')] = 0; N_uls: Annotated[float, Field(ge=0, description='kN, compression; used for shear only')] = 0
    M_rare: Annotated[Optional[float], Field(ge=0)] = None; M_quasi_permanent: Annotated[Optional[float], Field(ge=0)] = None
def cracked(b, bf, hf, d, As, n):
    """Neutral axis and second moment of the cracked section, tension steel only"""
    x = (-n*As+math.sqrt((n*As)**2+2*bf*n*As*d))/bf
    if x > hf: k = (bf-b)*hf; p = k+n*As; x = (-p+math.sqrt(p*p+2*b*(k*hf/2+n*As*d)))/b; I = bf*x**3/3-(bf-b)*(x-hf)**3/3+n*As*(d-x)**2
    else: I = bf*x**3/3+n*As*(d-x)**2
    return x, I
def check(s, F, creep, limit, seismic=False):
    b, h, bf, hf = s.b*1e3, s.h*1e3, (s.bf or s.b)*1e3, (s.hf or 0)*1e3; d = h-s.centroid*1e3; As = sum(q.number*math.pi*q.diameter**2/4 for q in s.bars); fck, fyk = s.fck, s.fyk; o = []
    if bf < b or (s.bf and s.bf > s.b and not s.hf): raise MidasError('The flange must be at least as wide as the web, and needs hf.')
    if s.centroid <= s.cover or d <= 0 or hf >= h: raise MidasError('cover, centroid, hf and h do not fit together.')
    if not s.hf or bf == b: bf, hf = b, h
    fcd = .67*fck/1.5; fyd = fyk/1.15; Es = 2e5; T = As*fyd; xs = T/(fcd*bf)                       # depth of the stress block = 0.8 x
    if xs > hf: xs = (T-fcd*(bf-b)*hf)/(fcd*b); C1 = fcd*(bf-b)*hf; MR = (C1*(d-hf/2)+(T-C1)*(d-xs/2))/1e6
    else: MR = T*(d-xs/2)/1e6
    x = xs/.8; eps = .0035*(d-x)/x; note = []
    if eps < fyd/Es:                                                     # steel does not yield: find the axis by equilibrium
        lo, hi = 1e-3, h/.8
        for _ in range(200):
            x = (lo+hi)/2; t = As*min(fyd, max(0, Es*.0035*(d-x)/x)); y = min(.8*x, h); c = fcd*(bf*y if y <= hf else (bf-b)*hf+b*y); lo, hi = (x, hi) if c < t else (lo, x)
        MR = ((c*(d-y/2)) if y <= hf else fcd*(bf-b)*hf*(d-hf/2)+fcd*b*y*(d-y/2))/1e6; note.append('Over-reinforced: the steel does not yield before the concrete fails. Change the section.')
    asmin = max(.26*FCTM(fck)/fyk, .0013)*b*d; ac = (bf*hf+b*(h-hf)) if bf > b else b*h
    row = lambda k, v, l, ok, cl, unit, more=None: o.append(dict({'check': k, 'value': round(v, 3), 'limit': round(l, 3), 'unit': unit, 'ok': bool(ok), 'clause': cl}, **(more or {})))
    row('Least tension steel', As, asmin, As >= asmin, '16.5.1.1', 'mm2, at least'); row('Most tension steel', As, .025*ac, As <= .025*ac, '16.5.1.1', 'mm2'); row('Steel yields', eps*1e3, fyd/Es*1e3, eps >= fyd/Es, '6.3.5 and 8.2', 'per mille, at least')
    K = min(2, 1+math.sqrt(200/d)); rho = min(.02, As/(b*d)); nu = .6*(1-fck/310); z = .9*d; fywd = min(fyk, 500)/1.15
    rs = s.stirrup_legs*math.pi*s.stirrup_diameter**2/4/(s.stirrup_spacing*1e3) if s.stirrup_diameter and s.stirrup_legs and s.stirrup_spacing else 0; wmin = .072*math.sqrt(fck)/fyk
    for f in F:
        t = {'forces': f.name} if f.name else {}
        row('Bending', f.M_uls, MR, f.M_uls <= MR, '8.2', 'kNm', t)
        scp = min(f.N_uls*1e3/ac, .2*fcd); VC = max(.12*K*(80*rho*fck)**.33+.15*scp, .031*K**1.5*math.sqrt(fck)+.15*scp)*b*d/1e3; aw = 1 if scp == 0 else 1+scp/fcd
        if f.V_uls <= VC: row('Shear without stirrups', f.V_uls, VC, True, '10.3.2', 'kN', t); why = 1
        else:
            VM = lambda c: aw*b*z*nu*fcd/(c+1/c)/1e3; cot = next((c/100 for c in range(250, 99, -1) if VM(c/100) >= f.V_uls), 1.0); VS = rs*z*fywd*cot/1e3
            row('Shear, web concrete', f.V_uls, VM(cot), f.V_uls <= VM(cot), '10.3.3.2', 'kN', dict(t, cot_theta=cot)); row('Shear, stirrups', f.V_uls, VS, f.V_uls <= VS, '10.3.3.2', 'kN', dict(t, needed_mm2_per_m=round(f.V_uls*1e3/(z*fywd*cot)*1e3, 1), given_mm2_per_m=round(rs*1e3, 1)))
            row('Least stirrups', rs/b*100, wmin*100, rs/b >= wmin, '10.3.3.5', '% , at least', t); row('Stirrup spacing', (s.stirrup_spacing or 9)*1e3, .75*d, (s.stirrup_spacing or 9)*1e3 <= .75*d, '16.5.2', 'mm', t)
            P_ = f.M_uls+f.V_uls*cot/2*z/1e3
            if P_ > MR: note.append('%s: with the extra pull from shear the bottom steel must carry %.0f kNm away from the place of the largest moment, more than its %.0f kNm. Extend the bars or shift the moment line (10.3.3).' % (f.name or 'Forces', P_, MR))
        Ec = ECM(fck)
        for k, m, e, cl, sl in (('rare', f.M_rare, Ec, .48*fck, .8*fyk), ('quasi-permanent', f.M_quasi_permanent, Ec/(1+creep), .36*fck, None)):
            if m is None: continue
            n = Es/e; xc, I = cracked(b, bf, hf, d, As, n); sc = m*1e6*xc/I; ss = n*m*1e6*(d-xc)/I; row('Concrete stress, '+k, sc, cl, sc <= cl, '12.2.1', 'MPa', t)
            if sl: row('Steel stress, '+k, ss, sl, ss <= sl, '12.2.2', 'MPa', t); continue
            fct = FCTM(fck); hc = min(2.5*(h-d), (h-xc)/3, h/2); r = As/(b*hc); phi = sum(q.number*q.diameter**2 for q in s.bars)/sum(q.number*q.diameter for q in s.bars); c = min(s.cover*1e3, 50); N_ = sum(q.number for q in s.bars); gap = b/N_; ae = Es/Ec
            sr = 3.4*c+.17*phi/r if gap <= 5*(c+phi/2) else 1.3*(h-xc); de = max((ss-.5*fct/r*(1+ae*r))/Es, .6*ss/Es); row('Crack width', sr*de, limit, sr*de <= limit, '12.3.4', 'mm', dict(t, spacing_of_cracks_mm=round(sr, 1), steel_stress_MPa=round(ss, 1)))
    bad = [c for c in o if not c['ok']]; return {'passed': not bad, 'moment_capacity_kNm': round(MR, 2), 'steel_mm2': round(As, 1), 'effective_depth_mm': round(d, 1), 'neutral_axis_mm': round(x, 1), 'checks': o, 'not_ok': ['%s: %s against %s %s' % (c['check'], c['value'], c['limit'], c['unit']) for c in bad], 'notes': note+['Partial factors: concrete 1.5, steel 1.15. Compression steel is not counted. Web steel works at fyk / 1.15 with fyk up to 500 MPa (eq. 10.7).',
        'Not covered: torsion, axial force with bending (columns), punching, fatigue, detailing and anchorage.', 'A preliminary hand check by formulas of IRC:112-2020. A responsible engineer must check it.']}
