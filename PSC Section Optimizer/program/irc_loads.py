"""Wind and temperature of IRC:6-2017 with its amendments, for make_mct.py. Wind: clause 209 of Amendment 10 (in force since 1 October 2026). Temperature: clause 215 of Amendment 6. m, m/s, kN/m2, deg C."""
import numpy as np
VB = [33, 39, 44, 47, 50, 55]; K100 = [1.05, 1.06, 1.07, 1.07, 1.08, 1.08]                                    # Table 1, 100 years
ZZ = [10, 15, 20, 30, 50, 100]
K2 = {1: [1.05, 1.09, 1.12, 1.15, 1.20, 1.26], 2: [1.00, 1.05, 1.07, 1.12, 1.17, 1.24], 3: [.91, .97, 1.01, 1.06, 1.12, 1.20], 4: [.80, .80, .80, .97, 1.10, 1.20]}      # Table 3, gust
KM = {1: [.78, .82, .85, .88, .93, .99], 2: [.67, .71, .75, .79, .84, .92], 3: [.50, .55, .58, .64, .70, .79], 4: [.24, .30, .34, .40, .48, .58]}                          # Table 4, hourly mean
GUST = {1: 2.0, 2: 2.0, 3: 2.5, 4: 3.5}
def wind(P, H, B, L):
    """Wind on the deck per m of bridge, kN and m: 0 = no live load, full speed; 1 = with live load, not above 36 m/s at the deck (cl. 209.5.2.4).
    Heights z are above the deck top. The solid barrier (1 m above the road) is in the exposed depth, the vehicles are 3 m high less the barrier."""
    t = int(P['terr']); k3 = 1.2 if P['hill'] else 1.0; wide = L > 40 or P['Hd'] > 20          # spans above 40 m: the larger of gust and hourly mean x gust factor
    def speed(Vb, z): return Vb*float(np.interp(Vb, VB, K100))*k3*float(np.interp(z, ZZ, K2[t]))
    def press(Vb, z):
        p = .6*speed(Vb, z)**2; m = GUST[t]*.6*(Vb*float(np.interp(Vb, VB, K100))*k3*float(np.interp(z, ZZ, KM[t])))**2; return max(p, m if wide else 0)/1000
    V0, V1 = speed(P['Vb'], P['Hd']), speed(P['VbL'], P['Hd']); cut = min(1.0, 36/V1)**2; d = H+P['twc']+1; cd = lambda d_: float(np.interp(B/d_, [1, 2, 6], [2.2, 1.5, 1.3])); al = .38 if wide else .25      # Table 6, 60 degrees, for the wide case
    p0, p1, pl = press(P['Vb'], P['Hd']), press(P['VbL'], P['Hd'])*cut, press(P['VbL'], P['Hd']+3)*cut; z = P['twc']+1-d/2; t0, t1, tl = p0*d*cd(d), p1*d*cd(max(d, 3)), pl*2*1.2
    return dict(Pz=p0, Pz1=p1, Vz=V0, Vz1=min(V1, 36), CD=cd(d), zT=z, zT1=z, zL=P['twc']+1.5, eV=B/4, wT0=t0, wL0=al*t0, wV0=.9*p0*B, wT1=t1, wL1=al*t1, wV1=.9*p1*B, wTL=tl, wLL=al*tl)
def temperature(Tmx, Tmn):
    """uniform rise and fall: concrete bridge Tmin to Tmax + 4, closed at the mean of the shade temperatures -/+ 10 (5 when the range is 20 or less)"""
    m = (Tmx+Tmn)/2; d = 10 if Tmx-Tmn > 20 else 5; return Tmx+4-(m-d), m+d-Tmn
TH = [.2, .4, .6, .8, 1.0, 1.5]
T15A = {50: ([[13.2, 4.9, .3], [17.2, 4.6, 1.4], [17.6, 4, 1.8], [17.8, 4, 2.1], [17.8, 4, 2.1], [17.8, 4, 2.1]], [[-3.1, -1, -.2, -1.2], [-6.4, -2.3, -.6, -3.2], [-8.7, -2.7, -1.2, -4.9], [-9.8, -2.4, -1.2, -5.8], [-10.3, -2.1, -1.2, -6.3], [-10.6, -.7, -.8, -6.6]]),
        100: ([[8.5, 3.5, .5], [12, 3, 1.5], [13, 3, 2], [13.5, 3, 2.5], [13.5, 3, 2.5], [13.5, 3, 2.5]], [[-2, -.5, -.5, -1.5], [-4.5, -1.4, -1, -3.5], [-6.5, -1.8, -1.5, -5], [-7.6, -1.7, -1.5, -6], [-8, -1.5, -1.5, -6.3], [-8.4, -.5, -1, -6.5]])}
def gradient(h, surfacing):
    """points (depth from the deck top, temperature) for heating and cooling: Fig. 15a and Table 15A, between 50 and 100 mm surfacing by proportion"""
    mm = min(max(surfacing*1000, 50), 100); P, N = ([float(np.interp(mm, [50, 100], [np.interp(h, TH, [r[i] for r in T15A[k][j]]) for k in (50, 100)])) for i in range(3+j)] for j in (0, 1))
    a = min(.3*h, .15); b = min(max(.3*h, .10), .25); c = min(.3*h, .10+mm/1000, h-a-b); u = min(.2*h, .25); v = min(max(.25*h, .20), h/2-u)
    return [(0, P[0]), (a, P[1]), (a+b, 0), (h-c, 0), (h, P[2])], [(0, N[0]), (u, N[1]), (u+v, 0), (h-u-v, 0), (h-u, N[2]), (h, N[3])]
