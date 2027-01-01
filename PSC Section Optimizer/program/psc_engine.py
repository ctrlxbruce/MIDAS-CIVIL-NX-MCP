"""PSC I-girder section optimizer - design engine (IRC:6-2017, IRC:112-2020, IRC:SP:105-2015).
Simply supported, precast post-tensioned I-girders with cast-in-situ deck. Units kN, m, MPa unless noted.
Every formula here is repeated as a live Excel formula by build_workbook.py; the two are compared in verify.py."""
import math, itertools, functools
import numpy as np

# ------------------------------------------------------------------ inputs (value, unit, basis, status)
INPUTS = {
 'Geometry of the bridge': {
  'Lee':  (30.0, 'm', 'Span, expansion joint to expansion joint', 'Given'),
  'off':  (0.9,  'm', 'Bearing centreline to expansion joint', 'Adopted'),
  'proj': (0.4,  'm', 'Girder end beyond bearing centreline', 'ASSUMED'),
  'B':    (8.4,  'm', 'Overall deck width', 'Given'),
  'kb':   (0.45, 'm', 'Crash barrier base width, IRC:5-2015 Fig. 2', 'Code'),
  'n':    (3,    'nos', 'Number of girders (script input AUTO tries several)', 'Adopted'),
  'ts':   (0.22, 'm', 'Deck slab thickness (transverse slab design is not part of this workbook)', 'Adopted'),
  'twc':  (0.065,'m', 'Wearing coat thickness, IRC:5-2015', 'Adopted'),
  'tdia': (0.3,  'm', 'Diaphragm thickness; ends and midspan', 'Adopted')},
 'Span / depth rule': {
  'rmin': (18.0, '', 'Smallest span/depth ratio allowed (deepest girder)', 'Given'),
  'rmax': (22.0, '', 'Largest span/depth ratio allowed (shallowest girder)', 'Given'),
  'basis':(1,    '', '1 = effective span / precast girder depth;  2 = joint-to-joint span / precast girder depth', 'ASSUMED')},
 'Materials': {
  'fcks': (35.0, 'MPa', 'Deck slab concrete grade', 'Adopted'),
  'gc':   (26.0, 'kN/m3', 'Prestressed / reinforced concrete with 100 to 200 kg steel per m3 (25 below, 27 above), IRC:6 cl. 203, Amendment 9', 'Code'),
  'gwc':  (22.0, 'kN/m3', 'Bituminous wearing coat, IRC:6-2017 cl. 203', 'Code'),
  'fyk':  (550.0,'MPa', 'Untensioned steel grade', 'Adopted'),
  'fyw':  (500.0,'MPa', 'Cap on fyk of shear steel, IRC:112-2020 cl. 10.3.3.2', 'Code'),
  'fpk':  (1863.26,'MPa','Strand tensile strength, as in the reference 30 m MIDAS model (IS 14268: 1860)', 'Given'),
  'fpy':  (1569.06,'MPa','Strand 0.1 % proof stress, as in the reference 30 m MIDAS model (0.87 fpk = 1621 by IRC:112-2020 cl. 6.3.5)', 'Given'),
  'a1':   (138.7,'mm2', 'Area of one 15.2 mm strand, as in the reference 30 m MIDAS model (IRC:112-2020 Table 18.4: 140)', 'Given'),
  'Ep':   (195.0,'GPa', 'Strand modulus, IRC:112-2020 cl. 6.3.5', 'Code'),
  'S':    (0.25, '', 'Cement coefficient, ordinary Portland cement, IRC:112-2020 cl. 6.4.2.2', 'Code')},
 'Prestress and losses': {
  'jack': (0.75, 'x fpk', 'Jacking stress, both ends, as in the reference 30 m MIDAS model', 'Given'),
  'mu':   (0.20, '1/rad', 'Friction, galvanised sheath, IRC:112-2020 Table 7.1', 'Code'),
  'kw':   (0.0030,'1/m', 'Wobble, galvanised sheath, IRC:112-2020 Table 7.1', 'Code'),
  'slip': (6.0,  'mm', 'Anchorage draw-in; confirm with prestressing supplier', 'ASSUMED'),
  'phi':  (0.09, 'm', 'Sheath outer diameter for up to 12 strands; confirm with supplier', 'ASSUMED'),
  'cov':  (0.075,'m', 'Clear cover to sheath, IRC:112-2020 cl. 15.3.1.2', 'Code'),
  'sa':   (0.325,'m', 'Anchor spacing, centre to centre; confirm with supplier', 'ASSUMED'),
  'ea':   (0.19, 'm', 'Anchor centre to side face; confirm with supplier', 'ASSUMED'),
  'ez':   (0.25, 'm', 'Anchor centre to soffit / girder top; confirm with supplier', 'ASSUMED'),
  'phi2': (0.11, 'm', 'Sheath outer diameter for 13 to 19 strands; confirm with supplier', 'ASSUMED'),
  'sa2':  (0.40, 'm', 'Anchor spacing for 13 to 19 strands; confirm with supplier', 'ASSUMED'),
  'ea2':  (0.23, 'm', 'Anchor centre to side face for 13 to 19 strands; confirm with supplier', 'ASSUMED'),
  'ez2':  (0.30, 'm', 'Anchor centre to soffit / girder top for 13 to 19 strands; confirm with supplier', 'ASSUMED'),
  'rel':  (2.5,  '%', '1000 h relaxation at 0.7 fpk, low relaxation strand, IRC:112-2020 Table 6.2', 'Code'),
  'RH':   (70.0, '%', 'Average relative humidity, as in the reference 30 m MIDAS model', 'Given')},
 'Construction timing': {
  'stg':  (1,    '', 'Stressing stages: 1 = all cables before the deck slab, as in the reference 30 m MIDAS model;  2 = part of the cables after the slab', 'Given'),
  't1':   (28.0, 'days', 'Girder age at stressing (stage 1), as in the reference 30 m MIDAS model', 'Given'),
  't2':   (29.0, 'days', 'Girder age when the deck slab is cast, as in the reference 30 m MIDAS model', 'Given'),
  't3':   (57.0, 'days', 'Girder age at barrier and wearing coat, and at stage 2 stressing if any, as in the reference 30 m MIDAS model', 'Given')},
 'End block': {
  'Ls':   (1.5,  'm', 'Length of thick web from girder end', 'Adopted'),
  'Lt':   (1.5,  'm', 'Length of web taper', 'Adopted')},
 'Live load': {
  'SV':   (0,    '', 'Special Vehicle (385 t) checked: 1 = yes, 0 = no, IRC:6-2017 cl. 204.5', 'ASSUMED'),
  'esv':  (0.3,  'm', 'Special Vehicle offset from carriageway centre, IRC:6-2017 cl. 204.5.3 maximum', 'Code'),
  'dist': (1,    '', 'Load sharing between girders: 1 = grillage (script),  2 = Courbon', 'Adopted')},
 'Criteria': {
  'strict':(1,   '', 'No tension under the frequent combination: 1 = required, 0 = not required. The code needs it only for very severe / extreme exposure (IRC:112-2020 Table 12.1); it also removes the fatigue check (cl. 5.3)', 'Adopted'),
  'tgon': (1,    '', 'Self-equilibrating temperature-gradient stress included: 1 = yes, 0 = no', 'Adopted'),
  'dson': (1,    '', 'Slab / girder differential shrinkage included: 1 = yes, 0 = no', 'Adopted'),
  'mui':  (0.7,  '', 'Joint roughness coefficient, rough surface, IRC:112-2020 cl. 10.3.4', 'Adopted')},
 'MIDAS model only (used by MAKE MCT; not used in the section search)': {
  'Vb':   (39.0, 'm/s', 'Basic wind speed without live load, IRC:6-2017 Fig. 10; example value, put in that of your site', 'ASSUMED'),
  'VbL':  (39.0, 'm/s', 'Basic wind speed with live load; the speed at deck level is capped at 36 m/s, IRC:6 cl. 209.5.2.4, Amendment 10', 'ASSUMED'),
  'hill': (1,    '', 'Valley with funnelling or lee side of a hill, wind speed x 1.2: 1 = yes, 0 = no, IRC:6 cl. 209, Amendment 10', 'ASSUMED'),
  'Hd':   (10.0, 'm', 'Top of the deck above the lowest ground or water, IRC:6 cl. 209, Amendment 10', 'ASSUMED'),
  'terr': (2,    '', 'Terrain category: 1 = sea coast, flat plain; 2 = open land, scattered obstructions; 3 = towns, woods; 4 = centres of large cities, IRC:6 cl. 209, Amendment 10', 'ASSUMED'),
  'Tup':  (25.0, 'C', 'Uniform temperature rise, as in the reference 30 m MIDAS model; by IRC:6 cl. 215 it is half the range of shade temperature + 10 + 4 at the site', 'Given'),
  'Tdn':  (25.0, 'C', 'Uniform temperature fall, as in the reference 30 m MIDAS model; by IRC:6 cl. 215 it is half the range of shade temperature + 10 at the site', 'Given'),
  'zone': (4,    '', 'Seismic zone: 2, 3, 4 or 5, IRC:6-2017 Table 16', 'ASSUMED'),
  'soil': (2,    '', 'Soil type: 1 = hard, 2 = medium, 3 = soft, IRC:6-2017 cl. 218.5.1', 'ASSUMED'),
  'Ieq':  (1.2,  '', 'Seismic importance factor, IRC:6-2017 Table 19', 'ASSUMED'),
  'Req':  (1.0,  '', 'Response reduction factor for the superstructure and bearings', 'ASSUMED')},
 'Rates for comparing sections (replace with your schedule of rates)': {
  'rc':   (9500.0,'Rs/m3', 'M45 girder concrete with formwork and erection', 'ASSUMED'),
  'rg':   (300.0,'Rs/m3', 'Extra for each 5 MPa above M45', 'ASSUMED'),
  'rp':   (165000.0,'Rs/t', 'Strand with sheath, anchors, stressing and grout', 'ASSUMED'),
  'r2':   (20000.0,'Rs/girder', 'Extra for a second stressing stage after the deck is cast', 'ASSUMED'),
  'rs':   (85000.0,'Rs/t', 'Untensioned steel', 'ASSUMED'),
  'qs':   (130.0,'kg/m3', 'Untensioned steel per m3 of girder', 'ASSUMED')},
}
def defaults(): return {k: v[0] for g in INPUTS.values() for k, v in g.items()}

# ------------------------------------------------------------------ search space (all in m)
SPACE = dict(bt=(.65,.75,.85,1.0,1.2), bb=(.65,.75,.85,.95), tb=(.20,.25,.30), bw=(.30,.35), tf=(.15,.20), strands=(10,12), nmax=9, n2max=2, grades=(45.0,50.0))
LONG = dict(SPACE, bt=(1.0,1.2,1.4), bb=(.75,.85,.95,1.05), tb=(.20,.25,.30,.35), strands=(12,15,19), nmax=8, n2max=3, grades=(50.0,55.0,60.0))   # used above 35 m
MID = dict(SPACE, bt=(.75,.85,1.0,1.2), bb=(.75,.85,.95), strands=(12,15,19), nmax=7, grades=(50.0,55.0))      # above 30 to 35 m, and 30 m with the Special Vehicle
def space(P): S_ = LONG if P['Lee'] > 35 else MID if P['Lee'] > 30 or (P['Lee'] == 30 and P['SV']) else SPACE; return S_ if P.get('stg', 1) == 2 else dict(S_, n2max=0)
def unit(P, ns): return P if ns <= 12 else dict(P, phi=P['phi2'], sa=P['sa2'], ea=P['ea2'], ez=P['ez2'])       # sheath and anchor sizes for the cable
DIA = .20   # the diaphragms end this far above the girder soffit
CB_A = .295625   # m2, crash barrier of IRC:5-2015 Fig. 2
HTF = .15   # top haunch height
def haunch(bb, bw): return max(.15, math.ceil((bb-bw)/2/.05-1e-9)*.05)   # bottom haunch at about 45 degrees

# ------------------------------------------------------------------ materials (IRC:112-2020)
def interp(x, X, Y): return float(np.interp(x, X, Y))
GR = [15,20,25,30,35,40,45,50,55,60]
fctm  = lambda f: interp(f, GR, [1.6,1.9,2.2,2.5,2.8,3.0,3.3,3.5,3.7,4.0])
fctk  = lambda f: interp(f, GR, [1.1,1.3,1.5,1.7,1.9,2.1,2.3,2.5,2.6,2.8])
Ecm   = lambda f: interp(f, GR, [27,29,30,31,32,33,34,35,36,37])*1000.0
beta_cc = lambda t, S: math.exp(S*(1-math.sqrt(28/t))) if t < 28 else 1.0
nu    = lambda f: 0.6*(1-f/310)
def creep(fck, h0, RH, t0):
    """Annexure A2.5, final value; h0 in mm"""
    fcm = fck+10; a1 = (43.75/fcm)**.7 if fcm > 45 else 1; a2 = (43.75/fcm)**.2 if fcm > 45 else 1
    return (1+(1-RH/100)/(.1*h0**(1/3))*a1)*a2*18.78/math.sqrt(fcm)/(.1+t0**.2)
def shrink(fck, h0, RH):
    """final total strain: autogenous (Table 6.6) + kh x drying (Tables 6.7, 6.8)"""
    ca = interp(fck, [30,35,45,50,60,65], [35,45,65,75,95,105])
    R = [20,50,80]; c = [interp(RH, R, v) for v in ([620,535,300],[480,420,240],[380,330,190])]
    return (ca+interp(h0, [100,200,300,500], [1,.85,.75,.7])*interp(fck, [25,50,75], c))*1e-6
def relax(r, rel): return 3*rel/100*interp(r, [.5,.6,.7,.8], [0,.5,1,1.8])      # Table 6.2, cl. 6.3.6

# ------------------------------------------------------------------ sections
def props(parts):
    y0 = A = Q = I = 0.0
    for b1, b2, h in parts:
        a = (b1+b2)/2*h; yc = h*(b1+2*b2)/(3*(b1+b2)); A += a; Q += a*(y0+yc)
        I += h**3*(b1*b1+4*b1*b2+b2*b2)/(36*(b1+b2))+a*(y0+yc)**2; y0 += h
    yb = Q/A; return A, yb, I-A*yb*yb
props_ = props
@functools.lru_cache(None)
def _pc(parts): return props_(parts)
def props(parts): return _pc(tuple(parts))
def shape(s, bw=None):
    w = bw or s['bw']; return [(s['bb'],s['bb'],s['tb']),(s['bb'],w,s['hb']),(w,w,s['D']-s['tb']-s['hb']-HTF-s['tf']),(w,s['bt'],HTF),(s['bt'],s['bt'],s['tf'])]
def width(s, y, bw=None):
    w = bw or s['bw']; D = s['D']
    return float(np.interp(y, [0,s['tb'],s['tb']+s['hb'],D-s['tf']-HTF,D-s['tf'],D], [s['bb'],s['bb'],w,w,s['bt'],s['bt']]))
def perim(s): return s['bb']+s['bt']+2*(s['tb']+s['tf']+math.hypot(s['hb'],(s['bb']-s['bw'])/2)+math.hypot(HTF,(s['bt']-s['bw'])/2)+s['D']-s['tb']-s['hb']-HTF-s['tf'])
def comp(p, beff, ts, m, D):
    A, yb, I = p; As = beff*ts*m; Ac = A+As; yc = (A*yb+As*(D+ts/2))/Ac
    return Ac, yc, I+A*(yc-yb)**2+As*ts*ts/12+As*(D+ts/2-yc)**2

# ------------------------------------------------------------------ live load on a simple beam (IRC:6-2017 cl. 204, 208)
_A = ([27,27,114,114,68,68,68,68], [1.1,3.2,1.2,4.3,3,3,3]); _R = ([80,120,120,170,170,170,170], [3.96,1.52,2.13,1.37,3.05,1.37])
VEH = {'A':  (_A[0]*2, _A[1]+[20.0]+_A[1]),        # two trains, 20.0 m between the last and first axle (Fig. 2: 18.5 m nose to tail)
       'RW': (_R[0]*2, _R[1]+[30.0]+_R[1]),        # two vehicles, 30 m axle to axle (cl. 204.1.1 note 1)
       'SV': ([60,95,95]+[180]*20, [3.2,1.37,5.427]+[1.5]*19)}
def impact(v, L):
    if v == 'SV': return 0.0
    L = min(L, 45.0)        # the curve formula is given for 3 to 45 m
    if v == 'A': return 4.5/(6+L)
    if v == 'RW': return .25 if L <= 12 else 4.5/(6+L)
    return .10 if 9 <= L <= 39 else 4.5/(6+L) if L > 39 else .25 if L <= 5 else .25-.15*(L-5)/4
@functools.lru_cache(None)
def beam_ll(v, L, x):
    """largest M and V at x with impact; every axle in turn is put at the section, both directions"""
    f = 1+impact(v, L)
    if v == 'RT':       # 70R tracked, 700 kN over 4.57 m
        c = 4.57; a = min(max(x-c*x/L, 0), L-c); k = 200; s = a+(np.arange(k)+.5)*c/k
        M = 700/k*np.where(s<x, s*(L-x), x*(L-s)).sum()/L; s = min(x, L-c)+(np.arange(k)+.5)*c/k
        return M*f, 700/k*((L-s)/L).sum()*f
    P, S = VEH[v]; p = np.r_[0, np.cumsum(S)]; P = np.array(P, float); M = V = 0
    for q in (p, p[-1]-p):
        for i in range(len(P)):
            s = x+q-q[i]; on = (s >= -1e-9)&(s <= L+1e-9)
            M = max(M, (P*on*np.where(s<x, s*(L-x), x*(L-s))).sum()/L); V = max(V, (P*on*np.where(s>=x-1e-9, L-s, -s)).sum()/L)
    return M*f, V*f

# ------------------------------------------------------------------ transverse placing and sharing
WH = {'A': (2.3, (-.9,.9)), 'R': (2.79, (-.965,.965)), 'SV': (3.0, (-1.35,-.45,.45,1.35))}    # overall width, wheel lines from vehicle centre
def lanes(CW): return 1 if CW < 5.3 else 2 if CW < 9.6 else 3 if CW < 13.1 else 4 if CW < 16.6 else 5 if CW < 20.1 else 6
def lane_red(k): return {1:1,2:1,3:.9,4:.8}.get(k, .8)
def arrangements(P):
    """(name, reduction, [(type, centre y), ...]) vehicles packed from one kerb with minimum clearances, then slid across"""
    CW = P['B']-2*P['kb']; N = lanes(CW); out = []; gA = min(1.2, max(.4, CW-4.9))       # Class A to Class A, IRC:6 Table 3
    sets = {('A',)*N}
    for r in range(1, N//2+1): sets.add(('R',)*r+('A',)*(N-2*r))
    for k in range(2, N): sets |= {('R',)*r+('A',)*(k-2*r) for r in range(k//2+1)}        # fewer lanes loaded, less reduction (cl. 205 note 1)
    if N >= 2: sets.add(('R',))
    for st in sorted(sets):
        for o in sorted(set(itertools.permutations(st))):
            y = 0; c = []
            for i, t in enumerate(o):
                y += (1.2 if t == 'R' else .15) if i == 0 else gA if t == o[i-1] == 'A' else 1.2; c.append((t, y+WH[t][0]/2)); y += WH[t][0]
            free = CW-y-(1.2 if o[-1] == 'R' else .15)
            if free < -1e-6: continue
            k = sum(2 if t == 'R' else 1 for t in o)
            for d in np.linspace(0, free, 7): out.append(('+'.join(o), lane_red(k), [(t, v+d-CW/2) for t, v in c]))
    if P['SV']: out += [('SV', 1.0, [('SV', e)]) for e in (P['esv'], 0.0, -P['esv'])]
    return out
def girders(P): S = P['B']/P['n']; return S, [(-(P['n']-1)/2+i)*S for i in range(int(P['n']))]
def lever(P, y, t):
    """share of one vehicle for loads near the support: slab simply supported between girders"""
    S, Y = girders(P); o = []
    for i, v in enumerate(Y):
        k = 0
        for u in WH[t][1]:
            d = (y+u-v)/S
            if (i == 0 and d < 0) or (i == len(Y)-1 and d > 0): k += 1+abs(d)
            else: k += max(0, 1-abs(d))
        o.append(k/len(WH[t][1]))
    return o
def courbon(P, y): 
    S, Y = girders(P); s2 = sum(v*v for v in Y); return [1/len(Y)+(y*v/s2 if s2 else 0) for v in Y]

class Grillage:
    """deck grillage: girders longitudinal, slab strips and three diaphragms transverse; DOF w, dw/dx, dw/dy"""
    def __init__(g, P, s, NX=16):
        L = P['Lee']-2*P['off']; S, Y = girders(P); g.L = L; g.Y = Y; g.n = len(Y); ed = P['B']/2
        ys = sorted({-ed, ed, *Y, *[(a+b)/2 for a, b in zip(Y, Y[1:])]}); xs = [L*i/NX for i in range(NX+1)]
        g.xs, g.ys, nx, ny = xs, ys, len(xs), len(ys); ND = 3*nx*ny; K = np.zeros((ND, ND)); g.id = lambda i, j: 3*(i*ny+j)
        E = Ecm(s['fck']); Es = Ecm(P['fcks']); A, yc, I = comp(props(shape(s)), min(S, beff(P, s)), P['ts'], Es/E, s['D'])
        J = sum(b*t**3/3 for b, t in ((s['bt'],s['tf']+HTF/2),(s['D']-s['tf']-s['tb'],s['bw']),(s['bb'],s['tb']+s['hb']/2)))+S*P['ts']**3/6*Es/E
        def add(a, b, EI, GJ, l, along):
            k = np.zeros((6,6)); r = [0,2,3,5]
            k[np.ix_(r,r)] += EI/l**3*np.array([[12,6*l,-12,6*l],[6*l,4*l*l,-6*l,2*l*l],[-12,-6*l,12,-6*l],[6*l,2*l*l,-6*l,4*l*l]])
            k[np.ix_([1,4],[1,4])] += GJ/l*np.array([[1,-1],[-1,1]])
            q = [a, a+2, a+1, b, b+2, b+1] if along else [a, a+1, a+2, b, b+1, b+2]     # w, twist, bending slope
            K[np.ix_(q,q)] += k; return q, k
        g.el = []; E *= 1000; Es *= 1000
        for j, y in enumerate(ys):
            if y in Y:
                g.el.append([add(g.id(i,j), g.id(i+1,j), E*I, E/2.4*J, L/NX, True) for i in range(NX)])
        for i in range(nx):
            b = L/NX*(.5 if i in (0,nx-1) else 1); hd = s['D']-s['tb'] if i in (0, NX//2, NX) else 0
            for j in range(ny-1):
                l = ys[j+1]-ys[j]; inner = hd and ys[j] >= Y[0]-1e-9 and ys[j+1] <= Y[-1]+1e-9
                add(g.id(i,j), g.id(i,j+1), Es*(b*P['ts']**3/12+(P['tdia']*hd**3/12 if inner else 0)), Es/2.4*(b*P['ts']**3/6+(hd*P['tdia']**3/3 if inner else 0)), l, False)
        fix = [g.id(i, ys.index(y)) for i in (0, nx-1) for y in Y]; g.free = np.setdiff1d(np.arange(ND), fix); g.inv = np.linalg.inv(K[np.ix_(g.free,g.free)]); g.ND = ND; g.nx = nx
    def solve(g, pts):
        F = np.zeros(g.ND)
        for x, y, p in pts:
            if not -1e-9 <= x <= g.L+1e-9: continue
            i = min(int(x/(g.L/(g.nx-1))), g.nx-2); tx = x/(g.L/(g.nx-1))-i; j = min(max(np.searchsorted(g.ys, y)-1, 0), len(g.ys)-2); ty = (y-g.ys[j])/(g.ys[j+1]-g.ys[j])
            for a, wa in ((i,1-tx),(i+1,tx)):
                for b, wb in ((j,1-ty),(j+1,ty)): F[g.id(a,b)] -= p*wa*wb
        U = np.zeros(g.ND); U[g.free] = g.inv@F[g.free]; m = (g.nx-1)//2; M = []; V = []
        for e in g.el:
            q, k = e[m-1]; M.append((k@U[q])[5]); q, k = e[0]; f = k@U[q]; V.append(abs(f[0]))
        return np.array(M), np.array(V)
def sharing(P, s):
    """rows (arrangement, girder type, DF_R, DF_A, reduction, DF_SV) for moment and shear: grillage and Courbon.  Also barrier factor"""
    g = Grillage(P, s); L = g.L; unit = {}; S, Y = girders(P)
    def one(t, y):
        key = (t, round(y,4))
        if key in unit: return unit[key]
        v = {'A':'A','R':'RW','SV':'SV'}[t]; Pv, sp = VEH[v]; pos = np.r_[0, np.cumsum(sp)]; w = WH[t][1]; Pv = np.array(Pv,float)
        def run(x0): return g.solve([(x, y+u, p/len(w)) for x, p in zip(x0+pos, Pv) for u in w])
        # moment: axle that gives the largest midspan moment;  shear: heavy end placed near the bearing
        f = lambda x0: sum(p*min(x, L-x)/2 for x, p in zip(x0+pos, Pv) if 0 <= x <= L)
        cand = [L/2-q for q in pos]; x0 = max(cand, key=f); m = run(x0)[0]/f(x0)
        rs = lambda pp: max((sum(p*(L-x)/L for x, p in zip(pp-q, Pv) if -1e-9 <= x <= L), q) for q in pp)
        vb = np.zeros(g.n); b, q0 = rs(pos); b2, q2 = rs(pos[-1]-pos); pp, q0 = (pos, q0) if b >= b2 else (pos[-1]-pos, q2); b = max(b, b2)
        for d in (0., .05*L):
            vb = np.maximum(vb, g.solve([(x, y+u, p/len(w)) for x, p in zip(pp-q0+d, Pv) for u in w])[1]/b)
        unit[key] = (m, vb); return unit[key]
    rows = {}
    for nm, red, vs in arrangements(P):
        tot = {k: {t: np.zeros(g.n) for t in ('R','A','SV')} for k in ('mg','vg','mc')}
        for t, y in vs:
            m, v = one(t, y); tot['mg'][t] += m; tot['vg'][t] += np.maximum(v, lever(P, y, t)); tot['mc'][t] += courbon(P, y)
        for i in range(g.n):
            key = (nm, 'edge' if i in (0, g.n-1) else 'inner'); r = rows.setdefault(key, {'red': red, 'm': (0,0,0), 'v': (0,0,0), 'c': (0,0,0)})
            for a, b in (('m','mg'),('v','vg'),('c','mc')):
                q = tuple(float(tot[b][t][i]) for t in ('R','A','SV'))
                if sum(q) > sum(r[a]): r[a] = q
    ye = P['B']/2-.1689; ybar = [(x, y, L/40) for x in (np.arange(40)+.5)*L/40 for y in (-ye, ye)]
    cb = max(g.solve(ybar)[0])/(L*L/8)
    return rows, float(cb)
def beff(P, s):
    """IRC:112-2020 cl. 7.6.1.2"""
    S, _ = girders(P); lo = P['Lee']-2*P['off']; b1 = (S-s['bw'])/2; return min(S, s['bw']+2*min(.2*b1+.1*lo, .2*lo, b1))

# ------------------------------------------------------------------ cable layout
NCM = 10    # most cables in one girder
NST = 9     # stations of the clearance check: u = distance from midspan / half cable length
def stations(P, L):
    lc = (L+2*P['proj'])/2; uB = (lc-P['Ls']-P['Lt'])/lc; return [0, .25, .5, .7*uB, .8*uB, .9*uB, uB, (lc-P['Ls'])/lc, 1.0]
def layout(P, s, n1, n2, full=False, us=None):
    """heights above soffit at midspan and ends, stage 1 first; None if it does not fit.
    Midspan: rows from the soffit, clear gap = sheath diameter. Ends: one anchor above the other; only when the depth is used up the lowest cables are anchored in pairs.
    Then the clear gap between all sheaths is checked along the girder (cl. 15.3.1). full=True also gives the sideways positions, at the positions us if given (0 = midspan, rising to 1 = girder end)."""
    f, c = P['phi'], P['cov']; D = s['D']; y = c+f/2; mid = []; ym = []; n = n1+n2
    if n > NCM: return None
    if P.get('row'): return one_row(P, s, n, full, us)
    while len(mid) < n:
        w = min(width(s, max(y-f/2,0)), width(s, y+f/2)); k = int((w-2*c-f)/(2*f)+1e-9)+1
        if w < 2*c+f-1e-9 or y > .6*D: return None
        k = min(k, n-len(mid)); mid += [round(y,9)]*k; ym += [(k-1-2*(j//2))*f*(1 if j%2 else -1) for j in range(k)]; y += 2*f      # outer places first
    ez = P['ez']; np_ = pairs(P, D, n); rows = n-np_
    if D < 2*ez or bwe(s) < 2*P['ea']-1e-9 or 2*np_ > n or (np_ and bwe(s) < P['sa']+2*P['ea']-1e-9): return None
    sp = min((D-2*ez)/(rows-1), .45) if rows > 1 else 0; h = sp*(rows-1); y0 = ez if np_ else min(max(props(shape(s, bwe(s)))[1], ez+h/2), D-ez-h/2)-h/2
    end = [round(y0+sp*(i//2 if i < 2*np_ else i-np_), 9) for i in range(n)]; ye = [(P['sa']/2*(1 if i%2 else -1) if i < 2*np_ else 0.0) for i in range(n)]
    path = []; gap = 9.; L = P['Lee']-2*P['off']
    sta = stations(P, L); uB = sta[6]
    for u in us or sta:
        zs = [a+(b-a)*u*u for a, b in zip(mid, end)]
        if u <= uB+1e-9: ys = [math.copysign(min(abs(v), max(0, min(width(s, max(z-f/2,0)), width(s, z+f/2))/2-c-f/2)), v) for v, z in zip(ym, zs)]; yB = ys
        else: t = (u-uB)/(1-uB); ys = [p+(q-p)*t for p, q in zip(yB, ye)]
        path.append((u, ys, zs)); need = 2*f if u <= .5 else f+min(f, .05)
        for i in range(1, n):
            for k in range(max(0, i-5), i): gap = min(gap, math.hypot(ys[i]-ys[k], zs[i]-zs[k])-need)
    if full: return mid, end, path, gap, np_
    return (mid, end) if gap >= -1e-6 else None
def drape(P, u):
    """height of a cable between midspan (0) and the end (1): parabola, or with P['cub'] the spline MIDAS draws through three points (level at midspan, no curvature at the end)"""
    u = abs(u); return 1.5*u*u-.5*u**3 if P.get('cub') else u*u
def one_row(P, s, n, full, us):
    """cables of the reference 30 m model: one vertical row in the middle of the web. Midspan 192 mm apart, the lowest P['row'] m above the soffit; ends 350 mm apart, centred on the girder depth"""
    f, D = P['phi'], s['D']; g = max(.192, 2*f); e = max(min(.35, (D-2*P['ez'])/max(n-1, 1)), P['sa']) if n > 1 else 0; y1 = max(P['row'], P['cov']+f/2); y0 = math.floor((D-e*(n-1))/2*100+1e-6)/100
    mid = [round(y1+g*i, 4) for i in range(n)]; end = [round(y0+e*i, 4) for i in range(n)]
    if D < 2*P['ez']+e*(n-1)-1e-9 or y0 < P['ez']-1e-9 or bwe(s) < 2*P['ea']-1e-9 or s['bw'] < f+2*P['cov']-1e-9 or mid[-1] > .6*D: return None
    L = P['Lee']-2*P['off']; path = [(u, [0.0]*n, [a+(b-a)*drape(P, u) for a, b in zip(mid, end)]) for u in us or stations(P, L)]; gap = min([z[i]-z[i-1]-(2*f if u <= .5 else f+min(f, .05)) for u, _, z in path for i in range(1, n)] or [9.])
    if full: return mid, end, path, gap, 0
    return (mid, end) if gap >= -1e-6 else None
def pairs(P, D, n): return max(0, n-int((D-2*P['ez'])/P['sa']+1e-9)-1)        # anchor levels that need two anchors side by side
def bwe(s): return min(s['bb'], s['bt'])

# ------------------------------------------------------------------ temperature gradient (IRC:6-2017 Fig. 16a), 60 strips
NSTR = 60
def gradT(H, d, rev):
    if not rev:
        h1 = min(.3*H,.15); h2 = max(min(.3*H,.25),.10); h3 = min(.3*H,.15)
        return np.interp(d, [0,h1,h1+h2,H-h3,H], [17.8,4,0,0,2.1])
    h1 = min(.2*H,.25); h2 = min(.25*H,.25)
    return np.interp(d, [0,h1,h1+h2,H-h1-h2,H-h1,H], [-10.6,-.7,0,0,-.8,-6.6])
def tgrad(P, s, be, m, C, E):
    """self-equilibrating stress (compression +) at soffit, girder top and slab top (slab in slab concrete)"""
    key = tuple(s[k] for k in ('D','bt','bb','tb','bw','tf','hb'))+(P['ts'], be, m, E)
    if key in _TG: return _TG[key]
    H = s['D']+P['ts']; dz = H/NSTR; out = []; d = (np.arange(NSTR)+.5)*dz; y = H-d; D = s['D']
    b = np.where(d < P['ts'], be*m, np.interp(y, [0,s['tb'],s['tb']+s['hb'],D-s['tf']-HTF,D-s['tf'],D], [s['bb'],s['bb'],s['bw'],s['bw'],s['bt'],s['bt']]))
    A = (b*dz).sum(); yy = (b*dz*y).sum()/A; Iy = (b*dz*y*y).sum()-A*yy*yy
    for rev in (0,1):
        T = gradT(H, d, rev); N = (b*dz*T).sum(); M = (b*dz*T*y).sum()-N*yy
        r = lambda v: E*1.2e-5*(float(gradT(H, H-v, rev))-(N/A+M*(v-yy)/Iy)); out.append((float(r(0)), float(r(D)), float(r(H)*m)))
    _TG[key] = out; return out
_TG = {}

# ------------------------------------------------------------------ the design check
def evaluate(P, s, cab, DF, full=False, quick=False):
    """s: D bt bb tb bw tf hb fck ; cab: n1 n2 ns ; DF: (rows, cb). Returns dict of results; r['ok'] and r['fail']"""
    P = unit(P, cab['ns']); r = {}; ts = P['ts']; D = s['D']; fck = s['fck']; E = Ecm(fck); Es = Ecm(P['fcks']); m = Es/E; S, _ = girders(P); L = P['Lee']-2*P['off']; n = int(P['n'])
    pm = props(shape(s)); pe = props(shape(s, bwe(s))); be = beff(P, s); Cm = comp(pm, be, ts, m, D); Ce = comp(pe, be, ts, m, D)
    r.update(A=pm[0], yb=pm[1], I=pm[2], Ac=Cm[0], yc=Cm[1], Ic=Cm[2], be=be, S=S, L=L)
    lay = cab.get('lay') or layout(P, s, cab['n1'], cab['n2'])
    if lay is None: return dict(ok=False, fail=['cable layout'])
    mid, end = lay; n1, n2, ns = cab['n1'], cab['n2'], cab['ns']; Ap = ns*P['a1']*1e-6; Pj = P['jack']*P['fpk']*Ap*1000; Lg = L+2*P['proj']; Ep = P['Ep']*1000
    trib = max(S, S/2+(P['B']-(n-1)*S)/2); wsw = pm[0]*P['gc']; wsl = trib*P.get('wet', ts*P['gc']); wcb = CB_A*P['gc']*2*max(DF[1]/2, 1/n) if P['dist'] == 1 else CB_A*P['gc']*2/n; wwc = P['twc']*P['gwc']*trib
    We = (pe[0]-pm[0])*P['gc']; Ls, Lt, pr = P['Ls'], P['Lt'], P['proj']; Mx = We*(Ls*(Ls/2-pr)+Lt/2*(Ls-pr+Lt/3)); Pd = P['tdia']*(D-DIA)*(S-s['bw'])*P['gc']
    xB = Ls-pr+Lt; X = [0.0]+[xB+k/4*(L/2-xB) for k in range(5)]
    if quick: X = X[-1:]
    f1, f2, f3 = (fck*1.0 if t >= 28 else (fck+10)*beta_cc(t, P['S'])-10 for t in (P['t1'],P['t2'],P['t3'])); r['fck1'] = f1
    h0 = 2*pm[0]/perim(s)*1000; ph = [creep(fck, h0, P['RH'], t) for t in (P['t1'],P['t2'],P['t3'])]; ecs = shrink(fck, h0, P['RH']); r.update(h0=h0, ph=ph, ecs=ecs, wsw=wsw, wsl=wsl, wcb=wcb, wwc=wwc, Pd=Pd, Mx=Mx)
    E1 = Ecm(f1); tg = tgrad(P, s, be, m, Cm, E) if P['tgon'] else [(0,0,0)]*2; r['tg'] = tg
    # differential shrinkage: slab shrinkage less girder shrinkage still to come, reduced by creep
    ts0 = 1000*ts; hs = ts0*2/2; es = shrink(P['fcks'], hs, P['RH']); bd = (P['t2']-3)/((P['t2']-3)+.04*h0**1.5); ed = max(es-ecs*(1-bd), 0)*P['dson']; psi = creep(P['fcks'], hs, P['RH'], 28); Fd = ed*Es*1000*be*ts*(1-math.exp(-psi))/psi
    r.update(ed=ed, Fd=Fd)
    dsb = (Fd/Cm[0]-Fd*(D+ts/2-Cm[1])*Cm[1]/Cm[2])/1000; dst = (Fd/Cm[0]+Fd*(D+ts/2-Cm[1])*(D-Cm[1])/Cm[2])/1000; r.update(dsb=dsb, dst=dst)
    grp = [(0,n1)]+([(n1,n1+n2)] if n2 else []); st = []; chk = {}
    def add(k, ok, val, lim): 
        v = chk.get(k); w = -val if lim == 0 else val/lim
        if v is None or (v[0] and not ok) or (v[0] == ok and w > v[3]): chk[k] = (ok, val, lim, w)
    fcd = .67*fck/1.5; fcs = .67*P['fcks']/1.5; fpd = P['fpy']/1.15
    for x in X:
        endx = x == 0; A, yb, I = pe if endx else pm; Ac, yc, Ic = Ce if endx else Cm; q = {'x': x}
        z = lambda y: (y-yb)/I; zc = lambda y: (y-yc)/Ic
        Msw = wsw*x*(L-x)/2+(0 if endx else Mx); Msl = wsl*x*(L-x)/2+Pd*min(x,L-x)/2; Mcb = wcb*x*(L-x)/2; Mwc = wwc*x*(L-x)/2
        # cable forces
        u = x/(L/2); F = []; xs = x+pr; lc = Lg/2; uc = (xs-lc)/lc
        for a, b in grp:
            ym = sum(mid[a:b])/(b-a); ye = sum(end[a:b])/(b-a); yy = ym+(ye-ym)*drape(P, uc); sl = (ye-ym)/lc*(3*abs(uc)-1.5*uc*uc if P.get('cub') else 2*abs(uc))
            ev = lambda q_: Pj*math.exp(-(P['mu']*(ye-ym)/lc*(1.5*(q_/lc)**2 if P.get('cub') else 2*q_/lc)+P['kw']*q_)); slope = (Pj-ev(lc))/lc; lset = math.sqrt(P['slip']/1000*Ep*1000*Ap/slope)
            if lset > lc: dd = (P['slip']/1000*Ep*1000*Ap-slope*lc*lc)/lc; f = ev(xs)-(2*slope*(lc-xs)+dd); pmax = Pj-slope*lc-dd
            else: f = ev(xs)-(2*slope*(lset-xs) if xs < lset else 0); pmax = Pj-slope*lset
            F.append([f*(b-a), yy, sl, b-a, pmax, lset])
        P1, y1, s1 = F[0][:3]; e1 = yb-y1; k1 = n1; q['P0'] = sum(f_[0] for f_ in F)      # after friction and anchor slip only
        sc = (P1/A+P1*e1*e1/I-Msw*e1/I)/1000; es1 = (k1-1)/(2*k1)*Ep/E1*sc*Ap*1000*k1; P1 -= es1
        pm_ = max(f_[4] for f_ in F)/Ap/1000; add('Strand stress after transfer (cl. 7.9.2(3))', pm_ <= min(.75*P['fpk'], .85*P['fpy']), pm_, min(.75*P['fpk'], .85*P['fpy'])); add('Jacking stress (cl. 7.9.2(1))', P['jack']*P['fpk'] <= .9*P['fpy']+1e-6, P['jack']*P['fpk'], .9*P['fpy'])
        t_b = (P1/A+(P1*e1-Msw)*yb/I)/1000; t_t = (P1/A-(P1*e1-Msw)*(D-yb)/I)/1000
        q.update(P1i=P1, y1=y1, Msw=Msw, Msl=Msl, Mcb=Mcb, Mwc=Mwc, t_b=t_b, t_t=t_t)
        add('Transfer: compression (A6-3.3)', max(t_b,t_t) <= .48*f1, max(t_b,t_t), .48*f1); add('Transfer: tension (A6-3.3)', min(t_b,t_t) >= -fctm(f1), min(t_b,t_t), -fctm(f1))
        d_b = t_b-Msl*yb/I/1000; d_t = t_t+Msl*(D-yb)/I/1000; q.update(d_b=d_b, d_t=d_t)
        add('Deck casting: compression', max(d_b,d_t) <= .48*f2, max(d_b,d_t), .48*f2); add('Deck casting: tension', min(d_b,d_t) >= -fctm(f2), min(d_b,d_t), -fctm(f2))
        P2 = y2 = s2 = 0.0
        if n2:
            P2, y2, s2 = F[1][:3]; e2 = yc-y2; k2 = n2; sc2 = (P2/Ac+P2*e2*e2/Ic)/1000; P2 -= (k2-1)/(2*k2)*Ep/E*sc2*Ap*1000*k2
            P1 -= Ep/E*(P2/Ac+P2*e2*(yc-y1)/Ic)*Ap*n1
            g_b = (P1/A+(P1*e1-Msw-Msl)*yb/I+P2/Ac+P2*e2*yc/Ic)/1000; add('Stage 2 stressing: compression', g_b <= .48*f3, g_b, .48*f3); q['g_b'] = g_b
        # long-term losses
        Msd = Mcb+Mwc
        kc = max(t_b, t_t)/(f1+10); nl = math.exp(1.5*(kc-.36)) if kc > .36 else 1.0; q['nl'] = nl        # non-linear creep above 0.36 fcm(t0), cl. 6.4.2.7
        def scr(y):   # creep-weighted elastic stress at height y, MPa
            v = nl*ph[0]*(P1/A+P1*e1*(yb-y)/I-Msw*(yb-y)/I)-ph[1]*Msl*(yb-y)/I-ph[2]*Msd*(yc-y)/Ic
            return (v+(ph[2]*(P2/Ac+P2*(yc-y2)*(yc-y)/Ic) if n2 else 0))/1000
        l1 = max(Ep/E*scr(y1),0)+ecs*Ep; l1 += relax(P1/(n1*Ap*1000*P['fpk']), P['rel'])*P1/(n1*Ap*1000); P1f = P1-l1*n1*Ap*1000; P2f = 0
        if n2:
            br = (P['t3']-3)/((P['t3']-3)+.04*h0**1.5); l2 = max(Ep/E*scr(y2)*ph[2]/ph[0],0)+ecs*(1-br)*Ep; l2 += relax(P2/(n2*Ap*1000*P['fpk']), P['rel'])*P2/(n2*Ap*1000); P2f = P2-l2*n2*Ap*1000
        pb = (P1f/A+P1f*e1*yb/I+(P2f/Ac+P2f*(yc-y2)*yc/Ic if n2 else 0))/1000; pt = (P1f/A-P1f*e1*(D-yb)/I+(P2f/Ac-P2f*(yc-y2)*(D-yc)/Ic if n2 else 0))/1000; ps = ((P2f/Ac-P2f*(yc-y2)*(D+ts-yc)/Ic)*m/1000 if n2 else 0)
        q.update(P1f=P1f, P2f=P2f, Pf=P1f+P2f, pb=pb, pt=pt, l1=l1)
        # deck casting, ultimate: strand force taken as the final stage 1 force, concrete at fcd in the top part of the bare girder (safe side)
        bx_ = bwe(s) if endx else s['bw']; fc2 = .67*f2/1.5*1000; Aa = (s['bt']*s['tf'])+(s['bt']+bx_)/2*HTF; At_ = max(P1f/fc2, Aa); Ar = max(A-At_, 0); Ab0 = s['bb']*s['tb']; Ab1 = (s['bb']+bx_)/2*s['hb']; kb_ = max((s['bb']-bx_)/s['hb'], 1e-6)
        t_ = (s['bb']-math.sqrt(max(s['bb']**2-2*kb_*min(max(Ar-Ab0,0),Ab1), 0)))/kb_; hw_ = max(Ar-Ab0-Ab1, 0)/bx_; y_ = min(Ar,Ab0)/s['bb']
        Qr = s['bb']*y_**2/2+s['tb']*(s['bb']*t_-kb_*t_**2/2)+s['bb']*t_**2/2-kb_*t_**3/3+bx_*hw_*(s['tb']+s['hb']+hw_/2); MRc = P1f*((A*yb-Qr)/(A-Ar)-y1) if At_ < A else 0.0; q['MRc'] = MRc
        if not endx: add('Deck casting: ultimate bending (A6-3.2)', 1.35*(Msw+Msl) <= MRc, 1.35*(Msw+Msl), MRc)
        # live load
        MR = max(beam_ll(v, L, x)[0] for v in ('RW','RT')); MA = beam_ll('A', L, x)[0]; VR = max(beam_ll(v, L, x)[1] for v in ('RW','RT')); VA = beam_ll('A', L, x)[1]; km = 'm' if P['dist'] == 1 else 'c'; kv = lambda w: w['v'] if P['dist'] == 1 else tuple(map(max, w['c'], w['v']))
        ML = max(w['red']*(w[km][0]*MR+w[km][1]*MA) for w in DF[0].values()); VL = max(w['red']*(kv(w)[0]*VR+kv(w)[1]*VA) for w in DF[0].values()); MS = VS = 0.0
        if P['SV']: ms, vs = beam_ll('SV', L, x); MS = max(w[km][2] for w in DF[0].values())*ms; VS = max(kv(w)[2] for w in DF[0].values())*vs
        q.update(ML=ML, VL=VL, MS=MS, VS=VS)
        # service stresses, compression +
        nb = -(Msw+Msl)*yb/I/1000-(Mcb+1.2*Mwc)*yc/Ic/1000+dsb; nt = (Msw+Msl)*(D-yb)/I/1000+(Mcb+1.2*Mwc)*(D-yc)/Ic/1000+dst; lb = yc/Ic/1000; lt = (D-yc)/Ic/1000
        tmin = min(tg[0][0], tg[1][0], 0); tmaxT = max(tg[0][1], tg[1][1], 0)
        if endx: nb -= dsb; nt -= dst
        fr = pb*.9+nb-max(.75*ML*lb-.5*tmin, .2*ML*lb-.6*tmin); fs = pb*.9+nb-.75*MS*lb if MS else 99.; qp = pb*.9+nb+.5*tmin
        rr = pb*.9+nb-max(ML*lb-.6*tmin, .75*ML*lb-tmin); rs = pb*.9+nb-MS*lb if MS else 99.
        cb = pb*1.1+nb+max(tg[0][0], tg[1][0], 0)*.6; ct = max(1.1*pt, .9*pt)+nt+max(ML*lt+.6*tmaxT, MS*lt); tt = min(1.1*pt, .9*pt)+nt+.6*min(tg[0][1], tg[1][1], 0)
        cs = ((Mcb+1.2*Mwc+max(ML,MS))*(D+ts-yc)/Ic*m/1000)+.6*max(tg[0][2],tg[1][2],0)+max(ps,0)*1.1; qc = max(1.1*pb+nb, max(1.1*pt,.9*pt)+nt+.5*tmaxT)
        q.update(fr=fr, fs=fs, qp=qp, rr=rr, rs=rs, cb=cb, ct=ct, tt=tt, cs=cs, qc=qc, nb=nb, nt=nt)
        add('Frequent: no tension (Table 12.1)', min(fr,fs) >= (0 if P['strict'] else -fctm(fck)), min(fr,fs), 0 if P['strict'] else -fctm(fck)); add('Quasi-permanent: decompression (Table 12.1)', qp >= 0, qp, 0)
        add('Rare: tension below fctm, uncracked (12.1)', min(rr,rs,tt) >= -fctm(fck), min(rr,rs,tt), -fctm(fck)); add('Rare: girder compression 0.48 fck (12.2.1)', max(cb,ct) <= .48*fck, max(cb,ct), .48*fck)
        add('Rare: slab compression 0.48 fck (12.2.1)', cs <= .48*P['fcks'], cs, .48*P['fcks']); add('Quasi-permanent: 0.36 fck, linear creep (12.2.1)', qc <= .36*fck, qc, .36*fck)
        # ULS bending, rectangular block (Annexure A2.9), slab then flange, haunch taken as web
        At = (n1+n2)*Ap; T = At*fpd*1000; ya = (n1*y1+n2*y2)/(n1+n2); H = D+ts; dp = H-ya; bwx = bwe(s) if endx else s['bw']; Cs = fcs*be*ts*1000
        Cf = fcd*s['bt']*s['tf']*1000
        if T <= Cs: a = T/(fcs*be*1000); MRd = T*(dp-a/2)
        elif T <= Cs+Cf: a2 = (T-Cs)/(fcd*s['bt']*1000); a = ts+a2; MRd = Cs*(dp-ts/2)+(T-Cs)*(dp-ts-a2/2)
        else: a3 = (T-Cs-Cf)/(fcd*bwx*1000); a = ts+s['tf']+a3; MRd = Cs*(dp-ts/2)+Cf*(dp-ts-s['tf']/2)+(T-Cs-Cf)*(dp-ts-s['tf']-a3/2)
        xu = a/.8; eps = .0035*(dp-xu)/xu+(P1f+P2f)/At/1000/Ep; duct = eps >= fpd/Ep and a < dp; zl = MRd/T
        MEd = 1.35*(Msw+Msl+Mcb)+1.75*Mwc+max(1.5*ML, 1.15*MS); q.update(MEd=MEd, MRd=MRd, xu=xu, zl=zl, eps=eps)
        add('ULS bending M_Ed <= M_Rd (cl. 8.2.1)', MEd <= MRd, MEd, MRd)
        if not endx: add('ULS strand yields before concrete crushes (8.2.1)', duct, fpd/Ep, eps)
        # shear
        Vg = wsw*(L/2-x)+(We*(Ls+Lt/2) if x < xB else 0); Vg += wsl*(L/2-x)+Pd/2; Vd = 1.35*(Vg+wcb*(L/2-x))+1.75*wwc*(L/2-x); VEd = Vd+max(1.5*VL, 1.15*VS); Vp = P1f*math.sin(math.atan(F[0][2]))+(P2f*math.sin(math.atan(F[1][2])) if n2 else 0); Vn = max(VEd-Vp, 0)
        # lever arm: 0.9 H where the section stays in compression at ULS and the bulb force is large enough (cl. 10.3.3.2)
        ub = pb-(1.35*(Msw+Msl)*yb/I+(1.35*Mcb+1.75*Mwc+max(1.5*ML,1.15*MS))*yc/Ic)/1000
        ut = pt+(1.35*(Msw+Msl)*(D-yb)/I+(1.35*Mcb+1.75*Mwc+max(1.5*ML,1.15*MS))*(D-yc)/Ic)/1000; sg = lambda y: ub+(ut-ub)*y/D
        Ab = s['bb']*s['tb']+(s['bb']+bwx)/2*s['hb']; hw = D-s['tb']-s['hb']-HTF-s['tf']; Fb = sg((s['tb']+s['hb'])/2)*Ab*1000; Fw = max(sg(s['tb']+s['hb']+hw/2),0)*bwx*hw*1000
        z_ = .9*H if ub >= 0 and Fb >= 1.25*Vn-Fw/3 else min(zl, .9*H)
        bn = bwx-(.5*P['phi']*(2 if endx and pairs(P, D, n1+n2) else 1) if P['phi'] > bwx/8 else 0); Vm45 = bn*z_*nu(fck)*fcd/2*1000; rat = min(Vn/Vm45, 1); ct_ = min(2.5, max(1, 1/math.tan(.5*math.asin(rat)))) if rat > 0 else 2.5
        Asw = max(Vn/(z_*min(P['fyk'],P['fyw'])/1.15*1000*ct_)*1e6, .072*math.sqrt(fck)/min(P['fyk'],P['fyw'])*bwx*1e6); q.update(VEd=VEd, Vp=Vp, Vn=Vn, z=z_, Vm45=Vm45, cot=ct_, Asw=Asw)
        add('Shear: web crushing V_Rd,max (10.3.3.2)', Vn <= Vm45, Vn, Vm45); add('Shear: stirrups within 2 legs 16 dia at 100', Asw <= 4021, Asw, 4021)
        vi = VEd/(z_*s['bt'])/1000; cap = .5*nu(P['fcks'])*fcs; Asi = max(vi/(P['mui']*min(P['fyk'],P['fyw'])/1.15), .0015)*s['bt']*1e6; q.update(vi=vi, Asi=Asi)
        add('Interface shear: concrete limit (10.3.4)', vi <= cap, vi, cap); add('Interface steel within 4 legs 16 dia at 100', Asi <= 8042, Asi, 8042)
        st.append(q)
    r['st'] = st
    if not quick:
        Mm = max(q['MEd']/q['zl'] for q in st); 
        for q in st[1:]: Ft = min(q['MEd']/q['zl']+.5*q['Vn']*q['cot'], Mm); add('Tension chord with shear shift (10.3.3.3(6))', Ft <= T, Ft, T)
        ml = st[-1]; wl = max(ml['ML'],ml['MS']); de = 5/48*.75*wl*L*L/(E*1000*Cm[2])*1000; r['defl'] = de; add('Live load deflection, frequent <= L/800 (12.4.1)', de <= L*1000/800, de, L*1000/800)
        hb_ = D/s['bt']; add('Erection: depth / flange <= 3.5 (11.4.1)', hb_ <= 3.5, hb_, 3.5); lb_ = L/s['bt']; add('Erection: length / flange (Eq. 11.16)', lb_ <= 70/hb_**(1/3), lb_, 70/hb_**(1/3))
        add('Web width for sheath cover (15.3.1.2)', s['bw'] >= P['phi']+2*P['cov']-1e-9, P['phi']+2*P['cov'], s['bw'])
        Pi = st[-1]['P1i']; ym = sum(mid[:n1])/n1; ye = sum(end[:n1])/n1; up = Pi*((pm[1]-ye)*L*L/8+(ye-ym)*5/48*L*L)/(E1*1000*pm[2])*1000; dn = 5/48*st[-1]['Msw']*L*L/(E1*1000*pm[2])*1000; r['camb'] = up-dn
        r['ratio'] = (L if P['basis'] == 1 else P['Lee'])/D; add('Span / depth within the set range', P['rmin']-1e-6 <= r['ratio'] <= P['rmax']+1e-6, r['ratio'], P['rmax'])
    r['chk'] = chk; r['fail'] = [k for k, v in chk.items() if not v[0]]; r['ok'] = not r['fail']; r['mid'], r['end'] = mid, end; r['cab'] = cab; r['s'] = s
    r['vol'] = vol(P, s); r['wst'] = strand(P, cab); r['cost'] = cost(P, s, cab)
    return r
def vol(P, s):
    A = props(shape(s))[0]; Lg = P['Lee']-2*P['off']+2*P['proj']; return A*Lg+2*(props(shape(s,bwe(s)))[0]-A)*(P['Ls']+P['Lt']/2)
def strand(P, c): return (c['n1']+c['n2'])*c['ns']*P['a1']*1e-6*7850*(P['Lee']-2*P['off']+2*P['proj']+1.2)/1000   # t, 0.6 m stressing length each end
def cost(P, s, c): v = vol(P, s); return v*(P['rc']+P['rg']*(s['fck']-45)/5)+strand(P, c)*P['rp']+v*P['qs']/1000*P['rs']+(P['r2'] if c['n2'] else 0)

# ------------------------------------------------------------------ optimisation
def depths(P):
    L = (P['Lee']-2*P['off']) if P['basis'] == 1 else P['Lee']; r = np.linspace(P['rmin'], P['rmax'], 5); lo = math.ceil(L/P['rmax']*100-1e-9)/100; hi = math.floor(L/P['rmin']*100+1e-9)/100
    return [float(min(max(round(float(L/v), 2), lo), hi)) for v in r]
def optimise(P, D, SP=None, DF=None):
    """cheapest section and cables that pass every check at depth D"""
    SP = SP or space(P); cand = []
    for fck, bt, bb, tb, bw, tf in itertools.product(SP['grades'], SP['bt'], SP['bb'], SP['tb'], SP['bw'], SP['tf']):
        s = dict(D=D, bt=bt, bb=bb, tb=tb, bw=bw, tf=tf, hb=haunch(bb,bw), fck=fck)
        if D/bt > 3.5 or (P['Lee']-2*P['off'])/bt > 70/(D/bt)**(1/3) or bt > P['B']/P['n']: continue
        for n2 in range(SP['n2max']+1):
            for n1 in range(1, SP['nmax']+1-n2):
                for ns in SP['strands']:
                    if bw >= unit(P, ns)['phi']+2*P['cov']-1e-9: cand.append((cost(P, s, dict(n1=n1,n2=n2,ns=ns)), len(cand), s, dict(n1=n1,n2=n2,ns=ns)))
    cand.sort(key=lambda c: c[:2])
    if DF is None: s0 = dict(D=D, bt=.85, bb=.75, tb=.25, bw=.3, tf=.15, hb=haunch(.75,.3), fck=SP['grades'][0]); DF = sharing(P, s0)
    tried = 0; why = {}; need = {}; Pj1 = P['jack']*P['fpk']*P['a1']/1000
    for c, _, s, cab in cand:
        tried += 1; k = id(s); lay = layout(unit(P, cab['ns']), s, cab['n1'], cab['n2'])
        if lay is None: why['cable layout'] = why.get('cable layout', 0)+1; continue
        A, yb, I = props(shape(s)); pj = Pj1*cab['ns']; n1, n2 = cab['n1'], cab['n2']; g = lambda y: (1/A+(yb-y)*yb/I)/1000
        if k in need:       # safe bounds: total loss at least 13 %, stage 1 force at least 82 % of jacking
            if (.9*.87)*pj*sum(map(g, lay[0])) < need[k][0]: why['Frequent: no tension (Table 12.1)'] = why.get('Frequent: no tension (Table 12.1)', 0)+1; continue
            if .82*pj*sum(map(g, lay[0][:n1]))-need[k][1] > need[k][2]: why['Transfer: compression (A6-3.3)'] = why.get('Transfer: compression (A6-3.3)', 0)+1; continue
        q = evaluate(P, s, cab, DF, quick=True)
        if k not in need: m = q['st'][-1]; need[k] = (.9*m['pb']-min(m['fr'],m['fs']) if P['strict'] else -1e9, m['Msw']*yb/I/1000, .48*q['fck1'])
        if not q['ok']:
            for k in q['fail']: why[k] = why.get(k, 0)+1
            continue
        q = evaluate(P, s, cab, DF)
        if q['ok']:
            DF2 = sharing(P, s); q2 = evaluate(P, s, cab, DF2)
            if q2['ok']: return refine(P, q2, DF2, tried)
        for k in q['fail']: why[k] = why.get(k, 0)+1
    return dict(ok=False, fail=sorted(why, key=why.get, reverse=True)[:3], tried=tried, D=D)

def refine(P, q, DF, tried):
    """small steps around the best grid section: 50 mm on flange and bulb, 25 mm on thicknesses and web, 1 strand, 1 cable"""
    best = q
    while True:
        s, c = best['s'], best['cab']; opts = []
        for db, dbb, dt, dw, df, dn, d1, d2 in itertools.product((-.05,0),(-.05,0,.05),(-.025,0,.025),(-.025,0),(-.025,0),(-1,0),(-1,0,1),(-1,0,1)):
            v = dict(s, bt=round(s['bt']+db,3), bb=round(s['bb']+dbb,3), tb=round(s['tb']+dt,3), bw=round(s['bw']+dw,3), tf=round(s['tf']+df,3))
            if v['bt'] < .6 or v['bb'] < .6 or v['tb'] < .2 or v['bw'] < .3 or v['tf'] < .15: continue
            v['hb'] = haunch(v['bb'], v['bw']); k = dict(n1=c['n1']+d1, n2=c['n2']+d2, ns=c['ns']+dn)
            if k['n1'] < 1 or not 0 <= k['n2'] <= space(P)['n2max'] or not 7 <= k['ns'] <= 19: continue
            w = cost(P, v, k)
            if w < best['cost']-1: opts.append((w, len(opts), v, k))
        for w, _, v, k in sorted(opts, key=lambda o: o[:2]):
            if not evaluate(P, v, k, DF, quick=True)['ok'] or not evaluate(P, v, k, DF)['ok']: continue
            D2 = sharing(P, v); r = evaluate(P, v, k, D2)
            if r['ok']: best, DF = r, D2; break
        else: best['DF'] = DF; best['tried'] = tried; return best
