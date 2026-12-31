"""Crack width of a prestressed girder under the frequent combination, IRC:112-2020 cl. 12.3.4, for girders that may have tension there (exposure moderate or severe, Table 12.1: 0.2 mm).
Cracked section by strain plane, concrete tension ignored, prestress x 0.9. The untensioned bars are those make_mct.py writes: 16 mm at the soffit, 60 mm from face to bar centre."""
from psc_engine import *
CB, DB = .060, 16
def soffit_bars(s): return max(3, math.ceil(2*(s['bb']/2-CB)/.125)+1)
def width_at(P, s, cab, r, q):
    """(crack width mm, stress in the bars MPa, uncracked soffit stress MPa), worst of the frequent combinations at one position"""
    P = unit(P, cab['ns']); D, ts = s['D'], P['ts']; H = D+ts; E = Ecm(s['fck']); m = Ecm(P['fcks'])/E; Ic, yc, dy = r['Ic'], r['yc'], .004; y = np.arange(dy/2, H, dy)
    b = np.where(y > D, r['be']*m, np.interp(y, [0, s['tb'], s['tb']+s['hb'], D-s['tf']-HTF, D-s['tf'], D], [s['bb'], s['bb'], s['bw'], s['bw'], s['bt'], s['bt']])); A = b*dy*1e6
    u = q['x']/(r['L']/2); nc = cab['n1']+cab['n2']; Ap = cab['ns']*P['a1']; xx = abs(1-(q['x']+P['proj'])/(r['L']/2+P['proj'])); st = [(a+(e-a)*xx*xx, Ap, P['Ep']*1000) for a, e in zip(r['mid'], r['end'])]+[(CB, soffit_bars(s)*math.pi*DB**2/4, 2e5)]
    out = (0.0, 0.0, 9.0)
    for M, t in ((.75*q['ML'], .5), (.2*q['ML'], .6), (.75*q['MS'], 0)):
        tg = r['tg'][1] if t else (0, 0, 0); lo = .9*q['pb']+q['nb']-M*yc/Ic/1000+t*tg[0]; hi = .9*q['pt']+q['nt']+M*(D-yc)/Ic/1000+t*tg[1]; top = (q['Mcb']+1.2*q['Mwc']+M)*(H-yc)/Ic/1000+t*tg[2]/m
        s0 = np.where(y < D, lo+(hi-lo)*y/D, top-(H-y)/(H-yc)*(q['Mcb']+1.2*q['Mwc']+M)*(H-yc)/Ic/1000)
        if lo >= 0: out = min(out, (0.0, 0.0, lo), key=lambda v: v[2]); continue
        eps = lambda x, v: np.interp(v, y, s0)/E+x[0]+x[1]*(v-yc)
        def res(x):
            d = (E*np.maximum(eps(x, y), 0)-s0)*A; N, Mo = d.sum(), (d*(y-yc)).sum()
            for v, a, e in st: k = e*min(eps(x, v), 0)*a; N += k; Mo += k*(v-yc)
            return np.array([N, Mo])
        x = np.zeros(2)
        for _ in range(80):
            f = res(x); J = np.array([(res(x+h)-f)/1e-7 for h in np.eye(2)*1e-7]).T; dx = np.linalg.solve(J, -f); x = x+dx
            if abs(dx).max() < 1e-12: break
        if abs(res(x)).max() > 500: return 9.0, 0.0, lo          # no equilibrium found: not accepted
        sg = 2e5*max(-eps(x, CB), 0); cr = y[eps(x, y) > 0]; xc = H-(cr[0] if len(cr) else 0); d = H-CB; hc = min(2.5*CB, (H-xc)/3, H/2); ro = st[-1][1]/(s['bb']*max(hc, .02)*1e6); sr = 3.4*(CB*1000-DB/2)+.425*.8*.5*DB/ro
        w = sr*max((sg-.5*fctm(s['fck'])/ro*(1+2e5/E*ro))/2e5, .6*sg/2e5); out = max(out, (w, sg, lo), key=lambda v: (v[0], -v[2]))
    return out
def width_max(P, s, cab, r): return max((width_at(P, s, cab, r, q) for q in r['st'][1:]), key=lambda v: (v[0], -v[2]))
