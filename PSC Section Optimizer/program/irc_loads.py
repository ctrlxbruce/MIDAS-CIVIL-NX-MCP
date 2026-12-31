"""Loads for make_mct.py. Wind: IRC:6-2017 clause 209 of Amendment 10 (in force since 1 October 2026). Temperature: the values of the reference 30 m MIDAS model. m, m/s, kN/m2, deg C."""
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
def gradient(h):
    """points (depth from the deck top, temperature) for heating and cooling, as in the reference 30 m MIDAS model: 17.8, 4 and 2.1 C; -10.6, -0.7, -0.8 and -6.6 C (IRC:6-2017, concrete bridge deck). Same values as gradT() of the engine"""
    a = min(.3*h, .15); b = max(min(.3*h, .25), .10); c = min(.3*h, .15); u = min(.2*h, .25); v = min(.25*h, .25)
    return [(0, 17.8), (a, 4), (a+b, 0), (h-c, 0), (h, 2.1)], [(0, -10.6), (u, -.7), (u+v, 0), (h-u-v, 0), (h-u, -.8), (h, -6.6)]
