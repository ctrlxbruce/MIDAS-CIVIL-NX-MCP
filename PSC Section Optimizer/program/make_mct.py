"""Writes a MIDAS Civil NX .mct of a PSC I-girder deck for any span. Model, load layout, construction stages and combinations are those of the reference model ref_30m.mct ("30m span corrected.mct"), see ref_mct.py.
python make_mct.py --span 35                    girder of the reference shape: depth by the span / depth ratio of the reference, cables in one row, strands chosen by the IRC:112 checks; --span 30 gives the reference file itself
python make_mct.py --span 35 --width 11 --n 4   also --depth 2.2 --strands 16 --set zone=5
python make_mct.py                              the optimised girder chosen on Input (in_sel) of PSC_Section_Optimization.xlsx, in the same layout
python make_mct.py --span 36 --optimised        best section of the Other Spans search (searched now if it is not stored), in the same layout
python make_mct.py --span 40 --girder-only      the one exception: no slab strips, girders and diaphragms only, wheel loads put on the girders by statics (older layout, mct_template.txt)
Units kN, mm."""
import argparse, json, math, os, re, sys
from psc_engine import *
from irc_loads import wind, gradient
import crack
HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE)
G_ = 9806.0; NM = 150         # modes as in the reference model (58 gave only 84 % of the vertical mass); *EIGEN-CTRL and every *SPLDCASE must agree
ZONE = {2: (.10, 0, 'II'), 3: (.16, 1, 'III'), 4: (.24, 2, 'IV'), 5: (.36, 3, 'V')}
SOIL = {1: (.40, 1.00, .25, 0, 'I'), 2: (.55, 1.36, .34, 1, 'II'), 3: (.67, 1.67, .42, 2, 'III')}
BAR = {10: 78.54, 12: 113.1, 16: 201.06, 20: 314.16, 25: 490.87, 32: 804.25}
PB = [(0,0),(.45,0),(.45,.1),(.275,.35),(.225,1.1),(.05,1.1)]      # crash barrier, IRC:5-2015 Fig. 2
def _pb(): c = [(p[0]*q[1]-q[0]*p[1], p[0]+q[0]) for p, q in zip(PB, PB[1:]+PB[:1])]; a = sum(k for k, _ in c)/2; return a, sum(k*v for k, v in c)/6/a
BARRIER = _pb()        # area m2, centre of mass from the deck edge m
f = lambda v: '%.6g' % (0.0 if abs(v) < 1e-12 else v)
def rng(ids):
    ids = sorted(set(ids)); o = []; s = p = ids[0]
    for v in ids[1:]+[None]:
        if v == p+1: p = v; continue
        o.append(str(s) if s == p else '%d %d' % (s, p) if p == s+1 else '%dto%d' % (s, p)); s = p = v
    return ' '.join(o)
def template():
    o = {}; k = None
    for l in open(os.path.join(HERE, 'mct_template.txt'), encoding='cp1252').read().split('\n'):
        if l.startswith('*'): k = l.split(';')[0].split(',')[0].rstrip(); o[k] = [l]
        elif k and l.strip(): o[k].append(l)
    return o
def stirrup(need):
    """lightest 2-leg stirrup giving at least need mm2/m"""
    c = [(2*BAR[d]*1000/s, d, s) for d in (10,12,16) for s in (200,175,150,125,100,90) if 2*BAR[d]*1000/s >= need-1]
    return min(c)

def torsion(P, s, L):
    """ULS torsion of the end zones and the steel for it, for each section: (T kNm, one leg At/s mm2/m, longitudinal Asl mm2).
    Steel: IRC:112-2020 cl. 10.5.2, strut at 45 degrees, thin-walled section girder + its slab, fywd = 0.8 fyk. The 0.9 on the closed area is fitted to the OK/NG limit of a MIDAS result (40 m, 3 girders).
    T is an ESTIMATE from two MIDAS results with 3 girders in Zone IV: 398 kNm at 28.2 m between bearings (reference 30 m model) and 366 kNm at 39 m, both in the end zone; scaled with weight per girder, seismic coefficient and height, plus span x barrier offset. MIDAS gives the real value; look at its torsion table."""
    n = int(P['n']); Sg, Y = girders(P); ey = P['B']/2-.225-Y[-1]; Lb = P['Lee']-2*P['off']; A = props(shape(s))[0]
    wt = lambda B, ts, n_, A_: B*ts/n_+A_+.12*B/n_               # weight of one girder line / unit weight, last term = barrier and wearing coat
    te = float(np.interp(Lb, [28.2, 39], [456, 330]))*max(1, Lb/39)*P['gc']/25*ZONE[int(P['zone'])][0]/.24*P['Ieq']/1.2/P['Req']*wt(P['B'], P['ts'], n, A)/wt(8.4, .22, 3, .9285)*(s['D']+P['ts'])/2.34; tb = 36*Lb/39*max(ey, 0)/1.175
    if L is None: tb *= 1/.15          # girder-only model: no slab to relieve the edge girder
    out = {}
    for i, k in {4: 1, 5: .97, 6: .97, 3: .85, 2: .45, 1: .52}.items():
        b = bwe(s) if i == 4 else s['bw']; A = props(shape(s, b))[0]+Sg*P['ts']; sl = math.hypot((s['bb']-b)/2, s['hb'])+math.hypot((s['bt']-b)/2, HTF); u = 2*Sg+2*P['ts']+s['bb']-s['bt']+2*(s['tb']+s['tf']+sl+s['D']-s['tb']-s['hb']-HTF-s['tf'])
        t = A/u; Ak = .9*(A-u*t/2); T = k*(te+tb); out[i] = (T, T*1e3/(2*Ak*.8*P.get('fywk', 500)), T*1e3*(u-4*t)/(2*Ak*.87*500))
    return out
def side(P, s, U, H, Lg, p):
    """move the points sideways by the few mm that keep the side cover on the curve between them too"""
    from check_mct import spline
    xs = np.linspace(0, Lg, 481); y = np.array([q[1] for q in p]); xp = np.array([q[0] for q in p]); z = H-spline([(q[0], q[2]) for q in p], xs); f_ = U['phi']; lim = []
    for x, v in zip(xs, z): a = min(x, Lg-x); w = bwe(s)+(s['bw']-bwe(s))*min(max((a-P['Ls'])/P['Lt'], 0), 1); lim.append(min(width(s, max(v-f_/2, 0), w), width(s, v+f_/2, w))/2-P['cov']-f_/2)
    for _ in range(60):
        over = np.abs(spline(list(zip(xp, y)), xs))-np.array(lim); i = int(over.argmax())
        if over[i] <= 1e-4: break
        k = min(max(int(np.searchsorted(xp, xs[i])), 2), len(xp)-2)
        for q in {k-1, k, len(xp)-1-k, len(xp)-k}:
            if 0 < q < len(xp)-1: y[q] -= math.copysign(min(abs(y[q]), over[i]+1e-4), y[q])
    return [(a, float(v), c, b) for (a, _, c, b), v in zip(p, y)]
def tile(P, Lg, xT):
    """slab strips that fill the deck from end to end without gap or overlap: an end strip a0 wide, then 2m equal strips, 2.0 m wide where the length allows it, so that the middle diaphragm sits on a joint.
    A strip is centred on its line of nodes, so the lines follow from the widths. A line may cut the web taper into two pieces, but it stays 120 mm away from every other node, and it never falls on a diaphragm."""
    pr, Ls = P['proj'], P['Ls']; best = None; keep = (0, pr, Ls, xT, Lg/2)
    for m in range(1, 80):
        if not .75 <= Lg/2/m <= 3.2: continue
        for a in {0.0}|{round(.2+.0125*i, 4) for i in range(161)}|{round(Lg/2-2*m, 6)}:
            w = (Lg-2*a)/2/m
            if a < 0 or 0 < a < .2 or a > w+1e-9 or not .75 <= w <= 2.6: continue
            ln = ([a/2] if a else [])+[a+(j+.5)*w for j in range(m)]; al = sorted(ln+list(keep)); d = min((v-u for u, v in zip(al, al[1:]) if v-u > 1e-6), default=0)
            if d < .12-1e-6 or any(abs(v-k) < .12-1e-6 for v in ln for k in (0, pr, Lg/2)) or sum(Ls+1e-6 < v < xT-1e-6 for v in ln) > 1: continue
            t = 10*abs(w-2)-min(d, .3)+(3 if ln[0] > pr else 0)      # first line behind the bearing, so that a wheel over the bearing also stands on a cross beam
            if best is None or t < best[0]-1e-9: best = (t, ln, [a]*(a > 0)+[w]*m)
    if not best: raise SystemExit('no slab strip layout found for this end block, taper and bearing position')
    return best[1:]
def static_share(Y, y, t):
    """share of one vehicle on each girder: every wheel line goes to the girders by statics (slab simply supported on the girders, overhang included), so the shares add to 1 and keep the position of the vehicle"""
    o = [0.0]*len(Y); w = WH[t][1]
    for u in w:
        v = y+u; i = min(max(sum(a <= v for a in Y)-1, 0), len(Y)-2) if len(Y) > 1 else 0; r = (v-Y[i])/(Y[i+1]-Y[i]) if len(Y) > 1 else 0; o[i] += (1-r)/len(w)
        if len(Y) > 1: o[i+1] += r/len(w)
    return o
def on_girders(M):
    """girder-only model: one lane and one moving case for each vehicle type on each girder; an arrangement of vehicles is the sum of these cases x (reduction x share of the girder)"""
    lane, case, arr = {}, {}, []; tn = {'A': 'CA', 'R': '70R', 'SV': 'SV'}; key = {v: k for k, v in M['case'].items()}
    def put(red, vs):
        r = {}
        for t, y in vs:
            for g, v in enumerate(static_share(M['Y'], y, t)): r[t, g] = r.get((t, g), 0)+red*v
        if min(r.values()) < -1e-6: raise SystemExit('a vehicle on the overhang lifts an inner girder; the girder-only file is not made for this deck')
        r = {k: round(v, 5) for k, v in r.items() if v > 1e-6}; vs = sorted(vs)
        if not any(a[1] == red and a[2] == vs for a in arr): arr.append(['LL-ARR%d' % (len(arr)+1), red, vs, r])
        for t, g in r: lane.setdefault((t, g), '%s G%d' % (tn[t], g+1)); case.setdefault((t, (g,), (1, 1, 1, 1)), 'LL-%s-G%d' % (tn[t], g+1))
    for red, cs in M['comb']+[(1.0, [c]) for c in M['sv']]:
        vs = [(key[c][0], y, i) for c in cs for i, y in enumerate(key[c][1])]; lanes_ = lambda v: sum(2 if t == 'R' else 1 for t, _, _ in v); rd = lambda v: 1.0 if v[0][0] == 'SV' else lane_red(lanes_(v)); full = rd(vs); put(full, [v[:2] for v in vs])
        for k in range(1, len(vs)):           # fewer vehicles only where their reduction is smaller
            for c in itertools.combinations(vs, k):
                if rd(c) > full+1e-9: put(rd(c), [v[:2] for v in c])
    o = {'A': 0, 'R': 1, 'SV': 2}; M.update(lane=dict(sorted(lane.items(), key=lambda k: (o[k[0][0]], k[0][1]))), case=dict(sorted(case.items(), key=lambda k: (o[k[0][0]], k[0][1]))), arr=arr); return M
def hogging(s, H, bars, z, Ap, ep0, Ep):
    """ultimate hogging moment (kNm) of the girder with the slab cracked: bars (diameter, y, z down from the slab top in mm), cables at heights z (m) with strain ep0; concrete block at the soffit. Gives 0.86 of the resistance MIDAS found for the reference girder (3367 kNm)"""
    fcd = .67*s['fck']/1.5; ab = [(math.pi*d*d/4, H-zz/1000) for d, _, zz in bars]; best = None
    def at(x):
        n = m = 0.0
        for k in range(60): h = (k+.5)*.8*x/60; c = fcd*width(s, h)*.8*x/60*1000; n -= c; m += c*h
        for a, h in ab: f_ = max(-478, min(478, .0035*(h-x)/x*2e5)); n += a*f_/1000; m -= a*f_*h/1000
        for h in z: f_ = max(0, min(1364, (ep0+.0035*(h-x)/x)*Ep*1000)); n += Ap*f_/1000; m -= Ap*f_*h/1000
        return n, -m
    lo, hi = .02, H*.9
    for _ in range(60):
        x = (lo+hi)/2; n, m = at(x); lo, hi = (x, hi) if n > 0 else (lo, x)
    return at((lo+hi)/2)[1]
def model(P, s, cab, DF, go=False):
    """everything the writer needs, in kN and mm; also returned to the checker"""
    q = evaluate(P, s, cab, DF); U = unit(P, cab['ns']); M = dict(P=P, s=s, cab=cab, q=q); mm = lambda v: round(v*1000, 3)
    D, ts, B = s['D'], P['ts'], P['B']; L = P['Lee']-2*P['off']; Lg = L+2*P['proj']; n = int(P['n']); S, Y = girders(P); H = D+ts; xT = P['Ls']+P['Lt']; half = Lg/2-xT
    if P['proj'] >= P['Ls']: raise SystemExit('girder beyond bearing must be shorter than the end block')
    ln, wd = tile(P, Lg, xT); X = sorted({round(x, 6) for x in [0, P['proj'], P['Ls'], xT]+ln}); X = [x for i, x in enumerate(X) if not i or x-X[i-1] > 1e-5]; X = X+[round(Lg/2, 6)]+[round(Lg-x, 6) for x in reversed(X)]; N = len(X); mid = N//2
    near = lambda v: min(range(N), key=lambda i: abs(X[i]-v)); ib = (near(P['proj']), mid, near(Lg-P['proj'])); wl = {}      # wl: node line -> width of its slab strip
    if go: wd = []             # the girders keep the same node lines, so their elements have the same numbers in both files
    for x, w in zip(ln, wd): wl[near(x)] = wl[near(Lg-x)] = w
    ed = B/2 > max(Y)+1e-6 and not go; yb = B/2-BARRIER[1]; YS = sorted(Y+([-B/2, B/2] if ed else [])+([-yb, yb] if ed and min(abs(yb-y) for y in Y+[B/2]) > .12 else [])); jg = [YS.index(y) for y in Y]
    jb = [min(range(len(YS)), key=lambda j: abs(YS[j]-v)) for v in (-yb, yb)]             # node lines of the two crash barriers, at their centre of mass
    nodes = {}; add = lambda x, y, z: nodes.setdefault(len(nodes)+1, (mm(x), mm(y), mm(z))) and len(nodes)
    grid = [[add(x, y, 0) if i in wl or j in jg else None for j, y in enumerate(YS)] for i, x in enumerate(X)]; ends = ib[::2]; top = {(i, g): add(X[i], Y[g], -H) for i in ends for g in range(n)}; bot = {(i, g): add(X[i], Y[g], -H-.3) for i in ends for g in range(n)}
    # ------------ sections: 1 to 3 midspan section with the stirrups of three zones, 4 end block, 5 and 6 web tapers
    st = q['st']; need = {1: max(st[4]['Asw'], st[5]['Asw']), 2: max(st[3]['Asw'], st[4]['Asw']), 3: max(st[1]['Asw'], st[2]['Asw'], st[3]['Asw']), 4: st[0]['Asw'], 5: max(st[0]['Asw'], st[1]['Asw'])}; need[3] = max(need[3], max(st[1]['Asw'], st[2]['Asw'])); need[6] = need[5]
    nj = {1: max(st[4]['Asi'], st[5]['Asi']), 2: max(st[3]['Asi'], st[4]['Asi']), 3: max(st[1]['Asi'], st[2]['Asi'], st[3]['Asi']), 4: st[0]['Asi'], 5: max(st[0]['Asi'], st[1]['Asi'])}; nj[6] = nj[5]
    tor = torsion(P, s, None if go else L); need = {i: v+2*tor[i][1] for i, v in need.items()}          # closed stirrups carry shear and torsion together
    need[5] = need[6] = max(need[5], need[3]); need[4] = max(need[4], need[5])          # never fewer stirrups towards the support, also where the thick web would need less
    stir = {i: stirrup(v) for i, v in need.items()}; con = {}
    for i, v in nj.items():        # stirrups run into the deck; extra 2-leg bars at the same spacing where the joint needs more
        v = v+2*tor[i][1]; a, d, p = stir[i]; ex = max(0, v-a); e = min([(0, 0, p)] if ex <= 0 else [(2*BAR[b]*1000/p, b, p) for b in (10,12,16) if 2*BAR[b]*1000/p >= ex-1] or [(9e9, 0, p)])
        while e[0] > 1e9:          # wider choice: closer stirrups
            c = sorted((2*BAR[b]*1000/t, b, t) for b in (10,12,16) for t in (200,175,150,125,100,90) if 2*BAR[b]*1000/t > stir[i][0]+1)
            stir[i] = a, d, p = c[0]; ex = max(0, v-a); e = min([(0, 0, p)] if ex <= 0 else [(2*BAR[b]*1000/p, b, p) for b in (10,12,16) if 2*BAR[b]*1000/p >= ex-1] or [(9e9, 0, p)])
        con[i] = (a+e[0], e[1], e[2])
    third = half/4; xs_t = [x for x in X if P['Ls']-1e-6 < x < xT+1e-6]; he, hm = bwe(s)*500-1, s['bw']*500; hw = [round(he+(hm-he)*(x-P['Ls'])/P['Lt'], 1) for x in xs_t]; HS = {1: (hm, hm), 2: (hm, hm), 3: (hm, hm), 4: (he, he)}
    for i, (a, b) in enumerate(zip(hw, hw[1:])): HS[5+2*i] = (a, b); HS[6+2*i] = (b, a)          # 5, 7 = tapers at the left end, 6, 8 = the same at the right end
    for d in (need, nj, stir, con, tor): d.update({i: d[5] for i in HS if i > 5})
    def gsec(i):
        a, b = X[i], X[i+1]; c = (a+b)/2; c = min(c, Lg-c)
        if c < P['Ls']: return 4
        if c < xT: return 5+2*sum(c > x for x in xs_t[1:-1])+(a > Lg/2)
        return 3 if c < xT+2*third else 2 if c < xT+3*third else 1
    el = {}; add_e = lambda m, sec, a, b: el.setdefault(len(el)+1, (m, sec, a, b)) and len(el)
    gird = [[add_e(1, gsec(i), grid[i][j], grid[i+1][j]) for i in range(N-1)] for j in jg]
    ws = sorted({mm(t) for t in wd}); ss = {w: 11+i for i, w in enumerate(ws)}; strip = []; dia = []
    for i in range(N):
        if i in ib: dia += [add_e(4, 10, grid[i][a], grid[i][b]) for a, b in zip(jg, jg[1:])]
        for j in range(len(YS)-1):
            if i in wl: strip.append(add_e(4, ss[mm(wl[i])], grid[i][j], grid[i][j+1]))
    M.update(nodes=nodes, grid=grid, top=top, bot=bot, X=X, YS=YS, Y=Y, jg=jg, el=el, gird=gird, wl=wl, ends=ends, strip=strip, dia=dia, ws=ws, ss=ss, stir=stir, con=con, tor=tor, need=need, nj=nj, Lg=Lg, L=L, H=H, S=S, n=n, ib=ib, mid=mid, Bc=S, U=U, HS=HS, jb=jb, yb=yb)
    # ------------ cables: points of the clearance check, both halves
    sta = stations(P, L); us = sorted(set(sta)|{round(sta[6]*i/16, 6) for i in range(1, 16) if min(abs(sta[6]*i/16-v) for v in sta) > .02}); lay = layout(U, s, cab['n1'], cab['n2'], full=True, us=us); path = lay[2]; nc = cab['n1']+cab['n2']; pts = []; y0 = path[0][1]; z0 = path[0][2]; twin = [(c, c+1) for c in range(0, nc-1) if abs(y0[c]+y0[c+1]) < 1e-9 < abs(y0[c]) and z0[c] == z0[c+1]]
    def even(ys, zs, u, marg):
        """cables of a pair at the same distance from the web centre, otherwise they bend the girder sideways; where the clear gap needs more, both cables move apart by the same amount"""
        ys = list(ys); f_ = U['phi']; a_ = Lg/2*(1-u); w = bwe(s)+(s['bw']-bwe(s))*min(max((a_-P['Ls'])/P['Lt'], 0), 1); n1 = cab['n1']
        lim = [max(0, min(width(s, max(z-f_/2, 0), w), width(s, z+f_/2, w))/2-P['cov']-f_/2) for z in zs]; need = 2*f_ if u <= .5 else f_+min(f_, .05); more = marg if u > .05 else 0
        for a, b in twin:
            v = min(abs(ys[a]), abs(ys[b])) if b < n1 or a >= n1 or abs(zs[a]-zs[b]) < .6*need else 0.0          # a pair with only one cable stressed in stage 1 goes sideways only as far as the gap needs
            ys[a], ys[b] = math.copysign(v, y0[a]), math.copysign(v, y0[b])
        for _ in range(400):
            hit = False
            for a in range(nc):
                for b in range(a+1, nc):
                    d = ys[b]-ys[a]; h = math.sqrt(max(0, (need+(more*min(1, abs(zs[a]-zs[b])/.1) if (a, b) in twin else 0))**2-(zs[b]-zs[a])**2)); m = h-abs(d)
                    if m <= 1e-5: continue
                    sg = math.copysign(1, d if abs(d) > 1e-6 else y0[b]-y0[a] if y0[a] != y0[b] else 1); hit = True; ys[a] -= sg*m/2; ys[b] += sg*m/2
                    for c in (a, b): ys[c] = math.copysign(min(abs(ys[c]), lim[c]), ys[c])
            if not hit: break
        return ys
    from check_mct import spline
    xf = np.linspace(0, Lg/2, 200); best = None
    for marg in (.02, .015, .01, .006, .003, .03):          # extra gap at the points, so that the curve between them keeps the clear gap; take the one with the least sideways pull in stage 1
        row = [(u, even(ys, zs, u, marg), zs) for u, ys, zs in path]; pt = []
        for c in range(nc):
            p = [(Lg/2*(1-u), ys[c], H-zs[c], u == 0) for u, ys, zs in row]; p = p[::-1]; p += [(Lg-x, y, z, b) for x, y, z, b in p[-2::-1]]; pt.append(side(P, s, U, H, Lg, p))
        yf = [spline([(p[0], p[1]) for p in c_], xf) for c_ in pt]; zf = [spline([(p[0], p[2]) for p in c_], xf) for c_ in pt]; rq = np.where(xf > Lg/4, 2*U['phi'], U['phi']+min(U['phi'], .05))
        sh = max([float((rq-np.hypot(yf[a]-yf[b], zf[a]-zf[b])).max()) for a in range(nc) for b in range(a)]+[-1]); pull = float(np.abs(sum(yf[:cab['n1']])).max()); k = (max(0, round(sh-.0003, 4)), pull)
        if best is None or k < best[0]: best = (k, pt)
    pts = best[1]
    M.update(pts=pts, nc=nc, F=P['jack']*P['fpk']*cab['ns']*P['a1']/1000)
    # ------------ loads, kN and m
    K = {}; K['cb'] = P['gc']*BARRIER[0]; K['yb'] = yb; tr = [S+((B/2-Y[-1])-S/2 if g in (0, n-1) else 0) for g in range(n)] if n > 1 else [B]; K['wet'] = [t*ts*P['gc'] for t in tr]; K['wc'] = [(t-(P['kb'] if g in (0, n-1) else 0))*P['twc']*P['gwc'] for g, t in enumerate(tr)]
    K['dia'] = [P['tdia']*(D-DIA)*P['gc']*(S-w)*(1 if 0 < g < n-1 else .5) for w in (bwe(s), s['bw']) for g in range(n)]          # end (first n) and midspan (last n), kN on each girder
    K.update(wind(P, H, B, L)); K['up'], K['dn'] = P['Tup'], P['Tdn']; NL = lanes(B-2*P['kb'])
    def train(v): W, sp = VEH[v]; h = len(W)//2; x = np.r_[0, np.cumsum(sp)]; on = [w if a_ <= Lg else 0 for w, a_ in zip(W, x)]; return sum(on[:h]), sum(on[h:])
    ta, tr_ = train('A'), train('RW'); K['br'] = max(.2*t[0]+.1*t[1] for t in (ta, tr_))+.05*sum(ta)*max(0, NL-2); K['llm'] = .2*max(NL*sum(ta), NL//2*sum(tr_))/Lg
    M['K'] = K; M['NL'] = NL
    # ------------ lanes: arrangements of the engine at the left kerb, centre and right kerb
    lane, case, comb = {}, {}, []; al = arrangements(dict(P, SV=0)); names = list(dict.fromkeys(a_[0] for a_ in al)); nR = max(a_[0].split('+').count('R') for a_ in al)
    def ln(t, y): return lane.setdefault((t, round(y, 3)), '%s%d' % ({'A': 'CA ', 'R': '70R ', 'SV': 'SV '}[t], 1+sum(k[0] == t for k in lane)))
    def cs(t, ys, sc): key = (t, tuple(round(y, 3) for y in sorted(ys)), sc); [ln(t, y) for y in key[1]]; return case.setdefault(key, '%s%d' % ({'A': 'LL-A', 'R': 'LL-70R', 'SV': 'LL-SV'}[t], 1+sum(k[0] == t for k in case)))
    for nm in names:
        ks = nm.split('+'); g7 = [a_ for a_ in al if a_[0] == nm]
        if len(set(ks)) == 1 and len(ks) < (NL if ks[0] == 'A' else nR): continue       # part-loaded cases of one vehicle type are inside the case with 0 to n lanes loaded
        seen = set()
        for a_ in [g7[i] for i in range(len(g7)) if i % 7 in (0, 3, 6)]:
            v = {t: [y for t_, y in a_[2] if t_ == t] for t in set(ks)}; key = str({t: [round(y, 3) for y in w] for t, w in sorted(v.items())})
            if key in seen: continue
            seen.add(key)
            if len(v) == 1: t = ks[0]; comb.append((1.0, [cs(t, v[t], (1, 1, .9, .8) if t == 'A' else tuple(lane_red(2*i) for i in (1, 2, 3, 4)))]))
            else: comb.append((a_[1], [cs(t, w, (1, 1, 1, 1)) for t, w in sorted(v.items())]))
    comb = [c for i, c in enumerate(comb) if c not in comb[:i]]
    sv = [cs('SV', [e], (1, 1, 1, 1)) for e in ((P['esv'], -P['esv']) if P['esv'] else (0.0,))] if P['SV'] else []
    # names as in the reference: L, C, R from the left kerb to the right one
    nw = {}
    for t, nm in (('A', 'CA'), ('R', '70R'), ('SV', 'SV')):
        k = [(k, v) for k, v in case.items() if k[0] == t]; k.sort(key=lambda q_: -sum(q_[0][1])/len(q_[0][1])); w = 'LCR' if len(k) == 3 else 'LR' if len(k) == 2 else None
        if w and len({len(q_[0][1]) for q_ in k}) == 1: nw.update({v: nm+' '+c for (_, v), c in zip(k, w)})
    o_ = {'A': 0, 'R': 1, 'SV': 2}; case = {k: nw.get(v, v) for k, v in sorted(case.items(), key=lambda q_: (o_[q_[0][0]], -sum(q_[0][1])/len(q_[0][1])) if nw else 0)}; no = {v: i for i, v in enumerate(case.values())}; comb = sorted([(a, [nw.get(v, v) for v in c]) for a, c in comb], key=lambda c: (len(c[1]), no[c[1][0]]) if nw else 0); sv = [nw.get(v, v) for v in sv]
    M.update(lane=lane, case=case, comb=comb, sv=sv, go=go); return on_girders(M) if go else M

def write(M):
    P, s, cab, q, K = (M[k] for k in ('P','s','cab','q','K')); T = template(); W = []; n, N, X = M['n'], len(M['X']), M['X']; H = M['H']; D = s['D']; ts = P['ts']; Bc = round(M['Bc']*1000, 1); gird = M['gird']; ge = [e for g in gird for e in g]
    def blk(k, *rows, h=None): W.append(h or T[k][0]); W.extend(l for l in T[k][1:] if h is None or l.lstrip().startswith(';')); W.extend(rows); W.append('')
    fck, fs = int(s['fck']), int(P['fcks']); db = fck <= 45 and P['gc'] == 25; gn = 'M%d' % fck; sn = 'M%d' % fs; w = lambda *a: W.extend(a)
    w(';---------------------------------------------------------------------------', ';  MIDAS CIVIL NX Text(MCT) File.', ';  PSC I-girder deck, span %g m joint to joint, %g m wide, %d girders, written by make_mct.py' % (P['Lee'], P['B'], n),
      ';  Girder %s, depth %.0f mm, top flange %.0f, bulb %.0f x %.0f, web %.0f; %d + %d cables of %d strands' % (gn, D*1000, s['bt']*1000, s['bb']*1000, s['tb']*1000, s['bw']*1000, cab['n1'], cab['n2'], cab['ns']))
    vol = props(shape(s))[0]*M['Lg']+2*(props(shape(s, bwe(s)))[0]-props(shape(s))[0])*(P['Ls']+P['Lt']/2); M['Wg'] = n*vol*P['gc']
    tot = dict(sw=M['Wg'], wet=sum(K['wet'])*M['Lg']+2*sum(K['dia'][:n])+sum(K['dia'][n:]), cb=2*K['cb']*M['Lg'], wc=sum(K['wc'])*M['Lg']); M['tot'] = tot
    w(';  Compare in MIDAS, total vertical reaction in kN: Self Weight %.0f, WET CONC. %.0f, SIDL CB.1 %.0f, SIDL WC.1 %.0f' % (tot['sw'], tot['wet'], tot['cb'], tot['wc']),
      ';  ASSUMED, confirm for the site: basic wind %g m/s (%g m/s with live load) at %g m height, %s terrain%s, uniform temperature +%g / -%g C, seismic zone %s, soil type %d, I = %g, R = %g' % (P['Vb'], P['VbL'], P['Hd'], 'TC%d' % P['terr'], ', valley or lee side of a hill x 1.2' if P['hill'] else '', P['Tup'], P['Tdn'], ZONE[int(P['zone'])][2], P['soil'], P['Ieq'], P['Req']),
      ';  Loads: crash barrier = nodal loads on its own line of nodes%s; all other loads on the deck = element beam loads, eccentricity type Offset (deck top), never Centroid.' % (' (girder-only file: on the edge girder nodes, with the moment)' if M['go'] else ''),
      ';  Stressing, construction stages, temperature and load combinations are those of the reference model "30m span corrected.mct": all cables one after the other at a girder age of %g days, before the slab; dead load, prestress, creep and shrinkage come into the combinations from the stages (CS).' % P['t1'],
      ';  Wind IRC:6 cl. 209 of Amendment 10, uplift a quarter of the width off the centre (on -Y; for wind from +Y read the mirrored girder); wind on the structure at full speed also together with live load, which is on the safe side; concrete %g kN/m3 (Amendment 9).' % P['gc'],
      ';  Impact is written as the part MIDAS adds to 1: %.4f for Class A and 70R means loads x %.4f. PSC design code: IRC:112-2020.' % (impact('A', M['L']), 1+impact('A', M['L'])),
      *((';  Frequent combination: tension allowed, crack width %.2f mm by hand calculation, limit 0.2 mm (IRC:112-2020 Table 12.1, exposure moderate or severe); decompression kept under permanent loads.' % M['w'][0],) if P.get('row') and not P['strict'] else ()),
      ';  ASSUMED: bearing layout and stiffness, nominal longitudinal bars, anchor and sheath sizes. The top bars of the girder also stand for the longitudinal steel of the deck slab, which MIDAS does not count', *((';  GIRDER-ONLY MODEL: no slab strips. Each girder keeps its composite section (girder + its own slab width); slab weight is load in WET CONC.',
      ';  Diaphragms stay (3 lines, weightless members, weight is in WET CONC.): they hold the girders against the torsion of the crash barrier and share the live load.',
      ';  Live load: lane on each girder, load applied on the lane element (LANE). LL-ARR combinations = sum of the girder cases x share of the vehicles by statics.',
      ';  Slab is not modelled as a deck plate: transverse wind and seismic results are not those of the full deck; use the model with slab for them.') if M['go'] else ()), ';---------------------------------------------------------------------------', '')
    for k in ('*VERSION','*PRODUCT-SOLVER-TYPE','*UNIT','*STRUCTYPE','*REBAR-MATL-CODE'): blk(k)
    blk('*NODE', *['%6d, %s, %s, %s' % (i, *map(f, p)) for i, p in M['nodes'].items()]); blk('*ELEMENT', *['%6d, BEAM  , %4d, %5d, %5d, %5d,     0,     0' % (i, *e) for i, e in M['el'].items()])
    cb = M['strip']+M['dia']; CB = 'DIAPHRAGMS' if M['go'] else 'CROSS BEAM'; gg = [M['grid'][i][j] for i in range(N) for j in M['jg']]
    def grp(nm, nd, ee):
        t = '   %s, %s, %s, 0' % (nm, rng(nd), rng(ee)); o = []
        while len(t) > 110: c = t.rfind(' ', 0, 100); o.append(t[:c]+' \\'); t = '        '+t[c+1:]
        return o+[t]
    blk('*GROUP', *grp('GIRDERS', gg+list(M['top'].values())+list(M['bot'].values()), ge), *grp(CB, sorted({v for e in cb for v in M['el'][e][2:]}), cb))
    blk('*BNDR-GROUP', ' RIGID, 0', ' ELASTIC, 0', ' SUPPORT, 0'); n1, n2 = cab['n1'], cab['n2']; ps = ['PS-%d' % (c+1) for c in range(M['nc'])]
    blk('*LOAD-GROUP', *[' '+g for g in ['DL','wet conc.','SIDL CB','SIDL WC','temp rise','temp fall','+ve tpg','-ve tpg','LL']+ps])
    E = lambda x: Ecm(x)/1000
    def conc(i, nm, x, wt): return '%5d, CONC , %-18s, 0, 0, , C, NO, 0.05, 2,  %.4e,   0.2,  1.2000e-05, %s, %s' % (i, nm, E(x), f(wt/1e9), f(wt/1e9/G_))
    dbm = lambda i, x: '%5d, CONC , %-18s, 0, 0, , C, NO, 0.05, 1, IRC(RC)    ,            , %-14s, NO, %.5g' % (i, 'M%d' % x, 'M%d' % x, 22*((x+10)/12.5)**.3)
    blk('*MATERIAL', dbm(1, fck) if db else conc(1, gn, fck, P['gc']), '    2, STEEL, Fe540             , 0, 0, , C, NO, 0.02, 1, IS(S)      ,            , Fe540         , YES, %g' % P['Ep'], dbm(3, fs), conc(4, sn+'_NOWT', fs, 0))
    blk('*TDM-TYPE', *['   NAME=C&S M%d, INDIA(IRC:112-2020), %g, %g, 1000, NR, 3, 0 ' % (x, x/1000, P['RH']) for x in (dict.fromkeys((fck, fs)))])
    blk('*TDM-ELAST', *['   NAME=COMP. M%d, CODE, INDIA(IRC:112-2020), %g, 2' % (x, (x+10)/1000) for x in dict.fromkeys((fck, fs))]); blk('*TDM-LINK', *['%5d, C&S M%d, COMP. M%d' % (i, x, x) for i, x in ((1, fck), (3, fs))])
    # sections
    web = D-s['tb']-s['hb']-HTF-s['tf']; A_ = ', '.join(f(round(v*1000, 3)) for v in (s['tf'], HTF, 0, 0, web, s['hb'], 0, 0, s['tb'])); hm, he = M['HS'][1][0], M['HS'][4][0]; B_ = lambda h: '       %s, %s, 0, 0, %s, 0, 0' % (f(h), f(s['bt']*500), f(s['bb']*500)); four = lambda h: ['       0, '+A_, B_(h), '       '+A_, B_(h)]
    flag = '       , , NO, NO, NO, NO, NO, NO, NO, NO, NO'; eg = (22*((fck+10)/12.5)**.3 if db else E(fck))/(22*((fs+10)/12.5)**.3); tl = '%s, %s, 0,   %.5g, 0, 0.2, 0.2, 1, NO, ' % (f(Bc), f(ts*1000), eg)
    cmp_ = lambda i, nm, h: ['%5d, COMPOSITE , %-18s, CT, 0, 0, 0, 0, 0, 0, YES, NO, NO, CI' % (i, nm), flag, *four(h), '       %s, 1, 0,   %s, ' % (f(Bc), tl)]
    tap = lambda i, nm, h1, h2: ['%5d, TAPERED   , %-18s, CT, 0, 0, 0, 0, 0, 0, 0, 0, YES, NO, NO, CPCI, 1, 1, CMP-CI' % (i, nm), '       1, 0,   %s,, YES, %s, %s' % (tl, f(Bc), f(Bc)), flag, *four(h1), *four(h2), '']
    rect = lambda i, nm, h, b: '%5d, DBUSER    , %-18s, CT, 0, 0, 0, 0, 0, 0, YES, NO, SB , 2, %s, %s, 0, 0, 0, 0, 0, 0, 0, 0' % (i, nm, f(round(h, 1)), f(round(b, 1)))
    HS = M['HS']; tn = lambda i: ('End-Mid', 'Mid-End')[i % 2 == 0]+(str((i-3)//2) if len(HS) > 6 else '')
    sec = [*cmp_(1, 'Mid zone 1', hm), *cmp_(2, 'Mid zone 2', hm), *cmp_(3, 'Mid zone 3', hm), *cmp_(4, 'End block', he), *[l for i in HS if i > 4 for l in tap(i, tn(i), *HS[i])], rect(10, 'Diaphragm', (D-DIA)*1000, P['tdia']*1000).replace('CT, 0, 0, 0, 0, 0, 0, YES', 'CT, 0, 1, 0, 0, 1, %s, YES' % f(-ts*1000)), *[rect(i, 'Slab %g' % b, ts*1000, b) for b, i in M['ss'].items()]]
    blk('*SECTION', *sec); blk('*COMP-GEN-SECT-PSC-DESIGN', *['%6d, NO,  0, 0, 0, 0, 0, 0, 0,  0, 0, 0, 0, 0, 0, 0' % i for i in HS]); blk('*DGN-SECT', *sec)
    # ordinary bars: nominal, 16 mm at the soffit, 12 mm on the faces, 60 mm from face to bar centre; Z down from the slab top
    c = 60.; bb, bt, tb, tf, Dm, tm = (v*1000 for v in (s['bb'], s['bt'], s['tb'], s['tf'], D, ts)); Hm = Dm+tm
    def lines(h):                      # (diameter, number, y and z of the first bar, y and z of the last bar)
        z0, z1 = tm+tf+HTF*1000, Hm-tb-s['hb']*1000; k = max(2, math.ceil((z1-z0)/200)+1); yb_, yt = bb/2-c, bt/2-c
        return [(16, max(3, math.ceil(2*yb_/125)+1), -yb_, Hm-c, yb_, Hm-c), (12, 2, -yb_, Hm-tb, yb_, Hm-tb), (*M['topbar'], -yt, tm+c, yt, tm+c), (12, k, c-h, z0, c-h, z1), (12, k, h-c, z0, h-c, z1)]
    bars = lambda h: [(d, y0+(y1-y0)*i/(k-1), z0+(z1-z0)*i/(k-1)) for d, k, y0, z0, y1, z1 in lines(h) for i in range(k)]
    # top bars: MIDAS checks the vertical earthquake (EQV) also on its own, without dead load, as a hogging moment: 0.45 x permanent moment for Zone IV, I = 1.2, R = 1 (0.43 in the MIDAS result of the reference model). The bars stand for the longitudinal steel of the deck slab too, which MIDAS does not count
    qm = M['q']['st'][-1]; Me = .45*ZONE[int(P['zone'])][0]/.24*P['Ieq']/1.2/P['Req']*(qm['Msw']+qm['Msl']+qm['Mcb']+qm['Mwc']); nt = [max(4, math.ceil(2*(bt/2-c)/v)+1) for v in (200, 125, 100)]; Ap_ = cab['ns']*P['a1']
    for M['topbar'] in [(d, k) for d in (12, 16, 20, 25, 32) for k in nt]:
        M['hog'] = (hogging(s, H, bars(M['HS'][1][0]), M['q']['mid'], Ap_, qm['Pf']*1000/(len(M['q']['mid'])*Ap_*P['Ep']*1000), P['Ep']), Me)
        if M['hog'][0] >= Me: break
    n_ = 1/eg; ac = {}
    for i, (h1, h2) in HS.items():
        ac[i] = [comp(props(shape(s, 2*h/1000)), M['Bc'], ts, n_, D)[1]*1000 for h in (h1, h2)]
    M['bars'] = {i: [bars(h) for h in HS[i]] for i in HS}; R, SM = [], []
    for i in HS:
        a, d, p = M['stir'][i]; leg = BAR[d]; long_ = sum(BAR[b[0]] for b in M['bars'][i][0]); long_ += BAR[16]*2*math.ceil(max(0, M['tor'][i][2]-long_)/2/BAR[16]);          # extra 16 mm bars for torsion only, not counted in bending
        v = (p, f(round(2*leg, 1)), p, f(round(leg, 1)), f(round(long_, 1)))
        R += ['   SECT=%d, YES, NO, NO' % i, '        YES, %d, 90, %s, NO, , , , , , YES, %d, %s, %s, YES, %d, %s, YES, 45, YES' % (*v, p, v[1])]
        R += ['        %s, P%d, 1, 1, %s, 0, %s, 0, 1' % (e, b, f(round(Bc/2+y, 2)), f(round(z, 2))) for e, bl in zip('IJ', M['bars'][i]) for b, y, z in bl]
        SM += [' SECT=%d, YES, YES, NO, 1, NO, 0, 0' % i, ' %d, %d' % tuple(len(lines(h)) for h in HS[i])]
        for h, z0 in zip(HS[i], ac[i]):
            for b, k, y1, z1, y2, z2 in lines(h): SM += [' 1, 0, 0, 0, %d, 0, YES, P%d, 0, 1, 1, 0, 0, 0, 0, 0' % (k, b), ' %s, %s, 0, 0, %s, %s, 0' % (f(round(y1, 2)), f(round(Hm-z1-z0, 2)), f(round(y2, 2)), f(round(Hm-z2-z0, 2))), ' 1, 1019.15, 56.5343']
        SM += [' YES, %d, 90, %s, NO, %d, 90, 184, 9000, 1, YES, %d, %s, %s, YES, %d, %s, YES, 45, YES, 0, 0, 0, 0, 0' % (p, v[1], p, p, v[3], v[4], p, v[1])]*2
    blk('*REBAR-PSC', *R)
    # cables
    blk('*TENDON-GROUP', *[' PS%d' % (c_+1) for c_ in range(M['nc'])])
    blk('*TDN-PROPERTY', '   Tendon, INTERNAL, 2, %s, %s, 7, 1, %s, %s, %s, %s, POST, %s, %s, YES, 0, , , ,, 0, NO, 0, 0, 5e-06, USER, , 0' % (f(cab['ns']*P['a1']), f(M['U']['phi']*1000), f(P['mu']), f(P['kw']/1000), f(P['fpk']/1000), f(P['fpy']/1000), f(P['slip']), f(P['slip'])))
    pr, pf = [], []
    for g, ids in enumerate(gird):
        for c_, pt in enumerate(M['pts']):
            nm = 'G%d-C%d' % (g+1, c_+1); pr += ['   NAME=%s, Tendon, BEAM, %s, 0, 0, SPLINE, 2D' % (nm, rng(ids)), '        PS%d, USER, 0, 0, NO, , 0, 0' % (c_+1), '        ELEMENT, END-I, %d, I-J' % ids[0], '        0, NO, 0, 0']
            yp = pt if any(abs(t[1]) > 1e-9 for t in pt) else [pt[0], pt[-1]]
            pr += ['        Y=%s, %s, %s, 0, 0, NONE, , , , NO' % (f(round(x*1000, 1)), f(round(y*1000, 1)), 'YES' if m else 'NO') for x, y, z, m in yp]+['        Z=%s, %s, %s, 0, 0, NONE, , , , NO' % (f(round(x*1000, 1)), f(round(-z*1000, 1)), 'YES' if m else 'NO') for x, y, z, m in pt]
            pf.append(' %s, FORCE, BOTH, %s, %s, 0, PS-%d' % (nm, f(round(M['F'], 1)), f(round(M['F'], 1)), c_+1))
    blk('*TDN-PROFILE', *pr)
    # load cases as in the reference; the permanent loads act in the stages only (type CS) and stand last in the list
    LC = [('Temp. Rise','T ',''),('Temp. Fall','T ',''),('+ve TPG','TPG',''),('-ve TPG','TPG',''),('Braking','BRK',''),('Longitudnal Wind Load (Str.)','W ',''),('Transverse Wind Load (Str.)','W ',''),('Uplift Wind Load (Str.)','W ',''),('Longitudnal Wind Load (LL)','WL',''),('Transverse Wind Load (LL)','WL',''),('LL Seis Mass','USER','20% live load for seismic mass IRC:6 218.5.2'),('Self Weight','D ',''),('WET CONC.','CS',''),('SIDL WC.1','CS',''),('SIDL CB.1','CS',''),('PREST.-LOAD.2','CS','')]
    blk('*STLDCASE', *['   %s, %s, %s' % t for t in LC])
    for k in ('*DGN-STEEL','*DGN-CONC'): blk(k)
    blk('*CONSTRAINT', '   %s, 1111111, SUPPORT' % rng(M['bot'].values())); mg = n//2; el = []
    for g in range(n):                 # local y of the link = across the deck, local z = along the girder; left end holds the length, middle girder holds the width
        for i in M['ends']: el.append('%6d, %5d, %5d, GEN  ,     0, NO, NO, NO, NO, NO, NO, 1e+06, %s, %s, 100000, 100000, 100000, NO, 0.5, 0.5, ELASTIC' % (len(el)+1, M['top'][i,g], M['bot'][i,g], '1e+06' if g == mg else '0.1', '1e+06' if i == M['ends'][0] else '0.1'))
    blk('*ELASTICLINK', *el); blk('*RIGIDLINK', *['%6d, 111111, %d, RIGID' % (M['grid'][i][M['jg'][g]], M['top'][i,g]) for g in range(n) for i in M['ends']])
    blk('*LOADTOMASS', '   XYZ, YES, YES, YES, YES, 9806', '   WET CONC., 1, SIDL CB.1, 1, SIDL WC.1, 1, LL Seis Mass, 1'); blk('*EIGEN-CTRL', '   LANCZOS, %d, 20, 1, 1e-10, NO, 0, 0, NO' % NM)
    # loads; kN/m = 1e-3 kN/mm
    def use(c_, k, *rows):
        W.append('*USE-STLD, '+c_); W.append(''); blk(k, *rows); W.append('; End of data for load case [%s] -------------------------' % c_); W.append('')
    def ul(e, d, v, g, ecc=0., a=0., b=1.):
        """beam load, always from the section offset point (type 1 = Offset = deck top on the girder axis), never from the centroid (type 0); ecc = m up for a horizontal load, m to +Y for a vertical one"""
        t = f(round(ecc*1000, 1)); return '%6d, BEAM   , UNILOAD, %s, NO , YES, 1, %s, %s, %s, NO, %s, %s, %s, %s, 0, 0, 0, 0, %s, NO, 0, 0, NO, ' % (e, d, 'LY' if d == 'GZ' else 'GZ', t, t, f(round(a, 6)), f(v/1000), f(round(b, 6)), f(v/1000), g)
    use('Temp. Rise', '*ELTEMPER', *['%6d, %s, temp rise' % (e, f(K['up'])) for e in ge]); use('Temp. Fall', '*ELTEMPER', *['%6d, %s, temp fall' % (e, f(-K['dn'])) for e in ge])
    for c_, g, pts in zip(('+ve TPG', '-ve TPG'), ('+ve tpg', '-ve tpg'), gradient(H)):
        o = []
        for e in ge: o += ['  %d, LZ, Top, %d, %s, YES' % (e, len(pts)-1, g)]+['    ELEMENT,  0, 0, 0, 0, 0, 3, %s, 3, %s, %s, %s' % (f(round(a[0]*1000, 1)), f(round(b[0]*1000, 1)), f(a[1]), f(b[1])) for a, b in zip(pts, pts[1:])]
        use(c_, '*BSTEMPER', *o)
    sp = [e for g in gird for e in g[M['ends'][0]:M['ends'][1]]]
    use('Braking', '*BEAMLOAD', *[ul(e, 'GX', K['br']/n/M['L'], 'LL') for e in sp])
    w0 = lambda k: max(K[k+'0'], K[k+'1'])
    for c_, d, v, z in (('Longitudnal Wind Load (Str.)','GX',w0('wL'),K['zT']),('Transverse Wind Load (Str.)','GY',w0('wT'),K['zT']),('Uplift Wind Load (Str.)','GZ',w0('wV'),-K['eV']),('Longitudnal Wind Load (LL)','GX',K['wLL'],K['zL']),('Transverse Wind Load (LL)','GY',K['wTL'],K['zL'])):
        use(c_, '*BEAMLOAD', *[ul(e, d, v/n, 'LL', z) for e in ge])
    use('LL Seis Mass', '*BEAMLOAD', *[ul(e, 'GZ', -K['llm']/n, 'LL') for e in ge]); use('Self Weight', '*SELFWEIGHT', '0, 0, -1, DL'); o = [ul(e, 'GZ', -K['wet'][g], 'wet conc.') for g in range(n) for e in gird[g]]
    for i in M['ib']:                  # diaphragm weight spread over its own thickness, on the bare girders
        for g in range(n):
            v = K['dia'][(n if i == M['mid'] else 0)+g]/P['tdia']
            for k in range(N-1):
                a, b = max(X[k], X[i]-P['tdia']/2), min(X[k+1], X[i]+P['tdia']/2); l = X[k+1]-X[k]
                if b > a+1e-6: o.append(ul(gird[g][k], 'GZ', -v, 'wet conc.', 0, (a-X[k])/l, (b-X[k])/l))
    use('WET CONC.', '*BEAMLOAD', *o); use('SIDL WC.1', '*BEAMLOAD', *[ul(e, 'GZ', -K['wc'][g], 'SIDL WC') for g in range(n) for e in gird[g]])
    # crash barrier: nodal loads on its own line of nodes, load per m x the deck length of each node; a moment only where that line is not at the centre of mass
    o = []; wl = M['wl'] or {i: (X[min(i+1, N-1)]-X[max(i-1, 0)])/2 for i in range(N)}
    for j, sg in zip(M['jb'], (-1, 1)):
        for i, t in sorted(wl.items()): o.append('%6d, 0, 0, %s, %s, 0, 0, SIDL CB, ' % (M['grid'][i][j], f(round(-K['cb']*t, 5)), f(round(-K['cb']*t*(sg*K['yb']-M['YS'][j])*1000, 3))))
    use('SIDL CB.1', '*CONLOAD', *o); use('PREST.-LOAD.2', '*TDN-PRESTRESS', *pf)
    # stages
    t1, t2, t3 = P['t1'], P['t2'], P['t3']; ta = min(14, round((t3-t2)/2)); dt = .2 if n1 <= 4 else math.floor(90/n1)/100; st = ['  NAME=CS-1, %g, YES, NO, NO, 5' % (t2-t1), '  STEP='+', '.join('%g' % round(dt*(i+1), 2) for i in range(n1)), '  AELEM=GIRDERS, %g' % t1, '  ABNDR=ELASTIC, DEFORMED, SUPPORT, DEFORMED, RIGID, DEFORMED', '  ALOAD=DL, FIRST, '+', '.join('PS-%d, %g' % (i+1, round(dt*(i+1), 2)) for i in range(n1)),
         '  NAME=CS-2, %g, YES, NO, NO, 5' % ta, '  ALOAD=wet conc., FIRST', '  NAME=CS-3, %g, YES, NO, NO, 5' % (t3-t2-ta), '  AELEM=%s, %g' % (CB, ta)]
    if n2: st += ['  NAME=CS-3A, 1, YES, NO, NO, 5', '  ALOAD='+', '.join('PS-%d, FIRST' % (n1+i+1) for i in range(n2))]
    blk('*STAGE', *st, '  NAME=CS-4, 10000, YES, NO, NO, 5', '  ALOAD=SIDL CB, FIRST, SIDL WC, FIRST')
    Z, zi, zn = ZONE[int(P['zone'])]; T1, cc, lo, si, sn_ = SOIL[int(P['soil'])]; fz = lambda t: Z/2*P['Ieq']/P['Req']*(2.5 if t <= T1 else cc/t if t <= 4 else lo)
    pt = ['%10.6f, %.9f' % (t, fz(t)) for t in sorted({0.0, T1, 4.0}|{round(.06*i, 2) for i in range(101) if .06*i > T1})]; fn = 'IRC6-ZONE-'+zn
    blk('*SFUNCTION', '   FUNC=%s, 1, 0, 1, 9806, 0.05, "IRC:6-2017 Zone %s (Z=%.2f) Soil %s, I=%.2f, R=%.2f", 1.000000' % (fn, zn, Z, sn_, P['Ieq'], P['Req']), '   IRC:SP:114-2018, %d, %d, 5, 1, %g, %g, 6,0 ' % (zi, si, P['Ieq'], P['Req']), *['      '+', '.join(pt[i:i+2]) for i in range(0, len(pt), 2)])
    o = []
    for nm, d, a, sc in (('EQ-T','XY',90,1.4),('EQ-L','XY',0,1.4),('EQ-V','Z',0,1.4*2/3)): o += ['   NAME=%s, %s, %d, %.4f, 1, NO, NO, LOG, , ANGLE, 0.3' % (nm, d, a, sc), '        CQC, NO, 0, YES', '        '+fn, '        '+','.join(['YES, 1']*NM)]
    blk('*SPLDCASE', *o); blk('*STAGE-CTRL'); blk('*MVLDCODE')
    # lanes on the middle girder; ECC positive = right hand of the element = -Y
    ref = [e for e in gird[mg]]; o = []
    for (t, y), nm in M['lane'].items():
        if M['go']: ref, ey, how = gird[y], 0, 'LANE, '
        else: ey, how = round((M['Y'][mg]-y)*1000, 1), 'CROSS, '+CB
        im = .0001 if t == 'SV' else impact({'A': 'A', 'R': 'RW'}[t], M['L']); o.append('   NAME=%s, %s, 0, 0, BOTH, %d, 0, NO, 0' % (nm, how, 1930 if t == 'R' else 1800)); r = ['%d, %s, 0, %s, 0, NO' % (e, f(ey), f(round(im, 4))) for e in ref]; o += ['          '+',   '.join(r[i:i+2]) for i in range(0, len(r), 2)]
    blk('*LINELANE(ID)', *o); blk('*VEHICLE'); o = []; VN = {'A': 'Class A', 'R': 'Class 70R', 'SV': 'Special Vehicle'}
    for i, ((t, ys, sc), nm) in enumerate(M['case'].items()): o += ['   NAME=%s, NO, %s, 2, , NO, , , 0, 1, %d' % (nm, ', '.join('%g' % v for v in sc), i+1), '        1, 0, %d, %s, %s' % (len(ys), VN[t], ', '.join(M['lane'][t, y] for y in ys))]
    blk('*MVLDCASE(ID)', *o); o = []; sl = Bc*tm/(Bc+tm); u2 = lambda h: 2*props(shape(s, 2*h/1000))[0]/perim(dict(s, bw=2*h/1000))*1000
    for i, (a, b) in HS.items(): o += ['   SEC=%d, CS-1, NORMAL, %s' % (i, 'YES' if a != b else 'NO'), '       1, ELEM, , CS-1, %g, 1, 1, 1, 1, 1, 1, 1, 1, %s, 0, 0' % (t1, f((u2(a)+u2(b))/2)), '       2, MATL, 3, CS-3, %g, 1, 1, 1, 1, 1, 1, 0, 1, %s, 0, 0' % (ta, f(sl))]
    blk('*CPOSECT4CS', *o)
    # combinations of the reference model, same names and factors; only the live load lines follow the lanes of this deck
    lc = T['*LOADCOMB']; hd = [l for l in lc[1:] if l.lstrip().startswith(';')]; rec = []
    for l in lc[1:]:
        if l.lstrip().startswith(';'): continue
        if l.startswith('   NAME='): rec.append([l, []])
        else: v = [x.strip() for x in l.split(',')]; rec[-1][1] += [tuple(v[i:i+3]) for i in range(0, len(v)-2, 3)]
    nmof = lambda r: r[0].split('=')[1].split(',')[0]; mixed = [c_ for c_ in M['comb'] if len(c_[1]) > 1 and not M['go']]; new = []
    for i, (red, cs) in enumerate(mixed): new.append(['   NAME=LL-MIX%d, CONC, STRENGTH, 0, 0, , 0, 0, 0, 1' % (i+1), [('MV', c_, f(red)) for c_ in cs]])
    arr = M['arr'] if M['go'] else []; sv_ = lambda a: a[2][0][0] == 'SV'
    for a in arr: new.append(['   NAME=%s, CONC, STRENGTH, 0, 0, , 0, 0, 0, 1' % a[0], [('MV', M['case'][t, (g,), (1, 1, 1, 1)], '%.5f' % v) for (t, g), v in sorted(a[3].items())]])
    for r in rec:
        nm = nmof(r)
        if arr and nm in ('LL-NORM', 'LL-SV'):
            e = [('CBC', a[0], '1') for a in arr if sv_(a) == (nm == 'LL-SV')]
            if e: new.append([r[0], e])
        elif nm == 'LL-NORM': new.append([r[0], [('MV', c_[1][0], '1') for c_ in M['comb'] if len(c_[1]) == 1]+[('CBC', 'LL-MIX%d' % (i+1), '1') for i in range(len(mixed))]])
        elif nm == 'LL-SV':
            if M['sv']: new.append([r[0], [('MV', c_, '1') for c_ in M['sv']]])
        elif M['sv'] or '-SV' not in nm: new.append([r[0], [t for t in r[1] if M['sv'] or '-SV' not in t[1]]])
    W.append(lc[0]); W.extend(hd)
    for a, b in new: W.append(a); W.extend('        '+', '.join('%s, %s, %s' % t for t in b[i:i+3]) for i in range(0, len(b), 3))
    W.append(''); blk('*ANAL-CTRL'); blk('*PERFORM-ANAL-ENTRY', '  All Moving Load Batch Analysis, 8, '+', '.join(str(i+1) for i in range(len(M['case']))))
    tail = '            ,            ,              , 0, NO, 1, , , , 0, 0, 0'; dd = lambda i, x: '%5d, CONC , %-18s, 1, IRC(RC)    ,            ,%-14s, NO, 1, NO, 0, IRC(RC), Fe550, Fe550, , , %s, NO, 0, 0,%s' % (i, 'M%d' % x, 'M%d' % x, f(.7*x/1000), tail)
    dg1 = dd(1, fck) if db else '%5d, CONC , %-18s, 2, %s, NO, 1, NO, 0, IRC(RC), Fe550, Fe550, , , %s, NO, 0, 0,%s' % (1, gn, f(fck/1000), f(.7*fck/1000), tail)
    st2 = next(l for l in T['*DGN-MATL'] if 'STEEL, Fe540' in l and not l.lstrip().startswith(';')); T['*DGN-MATL'] = [l for l in T['*DGN-MATL'] if l != st2]
    blk('*DGN-MATL', dg1, st2, dd(3, fs), '%5d, CONC , %-18s, 2, 0, NO, 1, NO, 0, , , , 0, 0, 0, NO, 0, 0,%s' % (4, sn+'_NOWT', tail)); blk('*DGN-REBAR-PSC', *R); blk('*PSC-DGN-PARAM'); al = rng(ge)
    blk('*PSC-DGN-OPTION', '   %s, 3, 3' % al); blk('*PSC-PRINT-OPT', '   %s, 3, 3, 3, 3, 3, 3, 3, 3' % al); blk('*PSC-EXPOSURE_CLASS', '   %s, YES, 0, 0, 0, 0' % al)
    blk('*PSC-SHEAR-CONNECTOR', *['   %s, YES, 2, 2, 90, 90, %s, %s, 0.5, 0.5' % (rng([e for e in ge if M['el'][e][1] == i]), f(round(a[0])), f(round(a[0]))) for i, a in M['con'].items()]); o = []
    for g, ids in enumerate(gird): r = ['%d, 0, 0' % e for e in ids]; o += ['   NAME=G%d, NO, 0' % (g+1), '        YES, %s' % f(round(M['Lg']*1000, 1))]+['        '+', '.join(r[i:i+7]) for i in range(0, len(r), 7)]
    blk('*SPAN-INFO', *o); blk('*SECTION MANAGER-REBAR', *SM); blk('*SECTION MANAGER-REBAR DESIGN', *SM); W.append('*ENDDATA'); return W
def save(M, out):
    t = '\r\n'.join(write(M))+'\r\n'; open(out, 'w', encoding='cp1252', newline='').write(t); return t
GIRDER = {'1800': dict(s=dict(D=1.8, bt=.65, bb=.65, tb=.30, bw=.35, tf=.20, hb=.15), P=dict(proj=.375, Ls=1.2, Lt=1.5))}      # girder and end geometry of the user's 30 m Zone IV model
TENS = ('Frequent: no tension (Table 12.1)', 'Rare: tension below fctm, uncracked (12.1)')
def judge(P, s, cab, q):
    """design checks not passed. For the reference girder (P['row'], strict = 0) tension is allowed in the frequent and rare combinations, as in the reference model, and the crack width is limited to 0.2 mm instead"""
    if not q.get('st'): return q['fail']
    if not P.get('row') or P['strict']: return q['fail']
    b = [k for k in q['fail'] if k not in TENS]; q['w'] = crack.width_max(P, s, cab, q) if not b else (9.0, 0, 0)
    return b+(['Frequent: crack width 0.2 mm (12.3.4)'] if not b and q['w'][0] > .2 else [])
def fixed(P, s):
    """cables for the reference girder: stressed as in the reference (all before the slab), 4 cables in one vertical row if they are enough, the fewest strands that pass every check, lowest grade first.
    The lowest cable is 164 mm above the soffit as in the reference; if that is not enough it goes down to the least cover before a strand is added"""
    low = P['cov']+P['phi']/2; only = P.pop('ns', None)
    for fck in (45., 50., 55.):
        t = dict(s, fck=fck); DF = sharing(P, t)
        for nc in (4, 3, 5) if P['Lee'] < 24 else (4, 5):
            for ns in [int(only)] if only else range(7, 20):
                for row in (.164, low):
                    p = dict(P, row=row); c = dict(n1=nc, n2=0, ns=ns); q = evaluate(p, t, c, DF)
                    if not judge(p, t, c, q): P['row'] = row; return t, c, DF
    raise SystemExit('no cable set passes for this girder at this span; nothing was written')
def pick(o):
    """(P, s, cab, DF) from the workbook, the stored results or a new search"""
    if not getattr(o, 'girder_only', False) and not getattr(o, 'optimised', False) and not getattr(o, 'option', None) and (getattr(o, 'girder', None) or getattr(o, 'depth', None) or getattr(o, 'strands', None) or getattr(o, 'as_given', False) or any(v is not None for v in (o.span, o.width, o.n)) or o.set):
        import ref_mct; from optimize import valid
        return ref_mct.reference(o, defaults, judge, valid)
    X = os.path.abspath(o.book or os.path.join(TOP, 'PSC_Section_Optimization.xlsx')); jf = os.path.join(HERE, 'results', os.path.splitext(os.path.basename(X))[0]+'.json')
    if getattr(o, 'girder', None):
        from optimize import read, valid
        P = read(X)[0] if os.path.exists(X) else defaults(); g = GIRDER[o.girder]; P.update(g['P'], SV=1, rmin=10., rmax=30., strict=0, stg=1); P.update({k: v for k, v in (('Lee', o.span), ('B', o.width), ('n', o.n), ('SV', o.sv)) if v is not None}); t = {k: float(v) for k, v in (t.split('=') for t in o.set)}
        if set(t)-set(defaults())-{'ns'}: raise SystemExit('unknown input: '+', '.join(set(t)-set(defaults())))
        P.update(t); P['n'] = int(P['n']); valid(P); k = fixed(P, g['s']); return (P, *k)
    if not os.path.exists(X) or not os.path.exists(jf): raise SystemExit('run optimize.py first; nothing found for '+X)
    j = json.load(open(jf)); D0 = defaults(); fix = {k: float(v) for k, v in (t.split('=') for t in o.set)}
    if set(fix)-set(D0): raise SystemExit('unknown input: '+', '.join(set(fix)-set(D0)))
    site = {'Vb','VbL','hill','Hd','terr','Tup','Tdn','zone','soil','Ieq','Req'}
    from optimize import read, valid
    P, ex = read(X); P['n'] = int(P['n']); new = {k: v for k, v in (('Lee', o.span), ('B', o.width), ('n', o.n), ('SV', o.sv)) if v is not None}; P1 = dict(P, **new, **fix)
    if not new and not (set(fix)-site):
        import openpyxl
        i = o.option or int(ex.get('sel', 1)); km = j['rows']['K']; w = openpyxl.load_workbook(X, data_only=True)['Sections']; g = lambda k: w.cell(km[k], 3+i).value; b = j['options'][int(ex.get('base', 1))-1 if i == 6 else i-1]; b = b if b['ok'] else min((q for q in j['options'] if q['ok']), key=lambda q: q['cost'])
        if any(g(k) is None for k in ('D','hb','tb')): raise SystemExit('the workbook has no calculated values; open it in Excel, save it and close it, then try again')
        return P1, {k: g(k) for k in ('D','bt','bb','tb','bw','tf','hb','fck')}, {k: int(g(k)) for k in ('n1','n2','ns')}, b['DF']
    valid(P1); same = lambda p: all(abs(p[k]-P1[k]) < 1e-9 for k in P1 if k not in site and k != 'n' and k in p)
    c = [(p, q) for p, q in j.get('others', []) if q and same(p) and (o.n is None or p['n'] == o.n)]
    if not c:
        from run_jobs import run, best
        from optimize import nums
        cn = [o.n] if o.n else [int(v) for v in nums(ex.get('counts', '3,4'))]; cs = [dict(P1, n=v) for v in cn]; print('Searching %g m ...' % P1['Lee']); r = run(cs); c = [(p, best(r[i])) for i, p in enumerate(cs)]; c = [t for t in c if t[1]]
        if not c: raise SystemExit('no section passed at this span and width; try more girders with --n')
    p, q = min(c, key=lambda t: t[1]['cost']*t[0]['n']); return dict(P1, n=int(p['n'])), q['s'], q['cab'], q['DF']
def layout_of(P, s, cab, DF, out, force=False, flush=True, reviewed=False, project_loads=None):
    """writes the deck in the layout of the reference model and checks the file"""
    import ref_mct as R, check_ref
    opt = not P.get('cub')
    if opt:                               # optimised section: ends, slab weight and special vehicle of the reference; tension in the frequent combination with the crack width of Table 12.1 instead
        P = dict(P, **R.GEO, gc=25., wet=6.5, twc=.065, gwc=22., SV=1, strict=0); DF = sharing(P, s)
    q = evaluate(P, s, cab, DF)
    if not q.get('st'): raise SystemExit('the cables do not fit in this section; nothing was written')
    same = P['Lee'] == 30 and P['B'] == 8.4 and P['n'] == 3 and s == R.REF and cab == dict(n1=4, n2=0, ns=12); bad = judge(dict(P, row=P.get('row') or .1), s, cab, q)
    if bad and not force and not same: raise SystemExit('design checks not passed: %s; nothing was written (--force writes it anyway)' % '; '.join(bad))
    for k, ok in (('zone', (2,3,4,5)), ('soil', (1,2,3))):
        if P[k] not in ok: raise SystemExit('%s must be one of %s' % (k, ok))
    pts = [[(x*1000, y*1000, z*1000, b) for x, y, z, b in p] for p in model(P, s, cab, DF)['pts']] if opt else R.cables(P, s, cab, q)
    r = R.build(P, s, cab, q, pts, torsion(P, s, P['Lee']-2*P['off']), flush=flush); r['reviewed'] = reviewed
    if project_loads:
        from reviewed_loads import project_inputs
        project_inputs(r, project_loads)
    t = R.write(r, 'PSC I-girder deck %g m' % P['Lee']); err, info, o, _ = check_ref.report(t); os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if os.path.exists(out): import shutil; shutil.copy2(out, out[:-4]+'_previous.mct')
    open(out, 'w', encoding='cp1252', newline='\r\n').write(t); print('\n'.join(o))
    print('Blocks with other values than the reference: '+(', '.join(dict.fromkeys(x.split(' ')[0] for x in info if x[0] == '*')) or 'none'))
    if err: os.replace(out, out+'.FAILED'); print('\n'.join('  ERROR '+b for b in err)); raise SystemExit('the file did not pass its own checks; kept as %s.FAILED' % os.path.basename(out))
    st = r['st']; h = r['hog']; w = q.get('w') or (0, 0, 0)
    for k in st: print('%-6s stirrups %d at %d: %.0f mm2/m, needed %.0f; slab joint %.0f mm2/m, needed %.0f' % (k, st[k]['d'], st[k]['p'], st[k]['given'], st[k]['need'], st[k]['js'], st[k]['need_joint']))
    print('Hogging by the vertical earthquake alone: M_Ed about %.0f, M_Rd about %.0f kNm%s' % (h['Me'], h['Mr'], '' if h['ok'] else '  NOT ENOUGH, more top bars are needed')); print('Quasi-permanent stress at the soffit %.2f MPa (+ compression); crack width %s' % (min(v['qp'] for v in q['st']), '%.3f mm in the frequent combination (limit 0.2)' % w[0] if w[0] and w[0] < 9 else 'not worked out'))
    if same and bad: print('This is the girder of the reference model with its loads, bars and cables%s. The own check finds: ' % ('; only the deck ends are flush with the girders' if flush else '')+'; '.join(bad))
    print('Girder M%d %.2f m deep, flanges %g / %g mm, web %g mm, %d cables of %d strands, %d girders' % (s['fck'], s['D'], s['bt']*1000, s['bb']*1000, s['bw']*1000, cab['n1']+cab['n2'], cab['ns'], P['n'])); print('DONE: '+out)
def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('--span', type=float); a.add_argument('--width', type=float); a.add_argument('--n', type=int); a.add_argument('--sv', type=int); a.add_argument('--girder', choices=list(GIRDER), help='1800 = 1.8 m deep girder at any span; the same as --depth 1.8'); a.add_argument('--depth', type=float, help='girder depth in m instead of span / 15.7'); a.add_argument('--strands', type=int, help='strands in each cable instead of the fewest that pass'); a.add_argument('--shape', choices=('wide', 'mct'), default='wide', help='wide = bulb wider than the end block, as in the pictures of the user (default); mct = girder of the 30 m reference file'); a.add_argument('--optimised', action='store_true', help='with --span: section of the optimiser instead of the reference shape'); a.add_argument('--option', type=int, choices=range(1, 7)); a.add_argument('--set', action='append', default=[]); a.add_argument('--out'); a.add_argument('--girder-only', action='store_true', help='no slab strips; loads on the girders, live load shared by statics'); a.add_argument('--book', help='workbook written by optimize.py, if not the one in the project folder'); a.add_argument('--force', action='store_true', help='write the file even if a design check fails'); a.add_argument('--as-given', action='store_true', help='end strips as in the 30 m file, 900 mm past the girder ends'); a.add_argument('--reviewed', action='store_true')
    a.add_argument('--jack-kn', type=float)
    a.add_argument('--project-load', action='append', default=[])
    o = a.parse_args()
    if o.project_load and not o.reviewed:
        a.error('Project loads require --reviewed')
    if o.reviewed and (not o.span or o.optimised or o.girder_only or o.option or o.force):
        a.error('Reviewed loads require the standard span-based deck and design checks.')
    if o.jack_kn is not None:
        if not o.reviewed or not o.strands or any(v.startswith('jack=') for v in o.set):
            a.error('Specify --reviewed and --strands without a jack ratio.')
        props = defaults()
        props.update({k: float(v) for k, v in (item.split('=', 1) for item in o.set)})
        capacity = props['a1'] * props['fpk'] * o.strands / 1000
        if not capacity > 0 or not .5 <= o.jack_kn / capacity <= .8:
            a.error('Requested jacking force outside optimiser range (0.50 to 0.80 of nominal capacity).')
        o.set.append('jack=%r' % (o.jack_kn / capacity))
    P, s, cab, DF = pick(o)
    if not o.girder_only:
        if o.sv == 0: print('The special vehicle stays in the model, as in the reference.')
        return layout_of(P, s, cab, DF, o.out or os.path.join(TOP, 'MCT', 'PSC_%gm_%dG%s%s.mct' % (P['Lee'], P['n'], '' if P['B'] == 8.4 else '_%gm wide' % P['B'], '_mct girder' if P.get('cub') else '_optimised' if o.optimised or o.option or not any(v is not None for v in (o.span, o.width, o.n, o.depth, o.strands)) and not o.set else '')), o.force, not o.as_given, o.reviewed, o.project_load)
    q = evaluate(P, s, cab, DF)
    if not q.get('st'): raise SystemExit('the cables do not fit in this section; nothing was written')
    bad = judge(P, s, cab, q)
    if bad and not o.force: raise SystemExit('design checks not passed: %s; nothing was written (--force writes it anyway)' % '; '.join(bad))
    for k, ok in (('zone', (2,3,4,5)), ('soil', (1,2,3)), ('terr', (1,2,3,4)), ('hill', (0,1))):
        if P[k] not in ok: raise SystemExit('%s must be one of %s' % (k, ok))
    M = model(P, s, cab, DF, o.girder_only); M['w'] = q.get('w'); out = os.path.join(TOP, 'MCT', 'PSC_%gm_%dG%s%s.mct' % (P['Lee'], P['n'], ('_D%s' % o.girder if o.girder else '')+('_SV' if P['SV'] else ''), '_GirderOnly' if o.girder_only else '')) if not o.out else o.out; os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    from check_mct import check
    if os.path.exists(out): import shutil; shutil.copy2(out, out[:-4]+'_previous.mct')
    t = save(M, out); bad, info = check(t, M); print('\n'.join(info))
    if bad: os.replace(out, out+'.FAILED'); print('\n'.join('  ERROR '+b for b in bad)); raise SystemExit('the file did not pass its own checks; kept as %s.FAILED' % os.path.basename(out))
    if q.get('w'): print('Crack width %.3f mm in the frequent combination (limit 0.2)' % q['w'][0])
    print('Hogging by the vertical earthquake alone: M_Ed about %.0f, M_Rd about %.0f kNm, top bars %d x %d mm; torsion estimate %.0f kNm at the end' % (M['hog'][1], M['hog'][0], M['topbar'][1], M['topbar'][0], M['tor'][4][0]))
    print('Girder M%d %.2f m deep, %d + %d cables of %d strands, %d girders' % (s['fck'], s['D'], cab['n1'], cab['n2'], cab['ns'], P['n'])); print('DONE: '+out)
if __name__ == '__main__': main()
