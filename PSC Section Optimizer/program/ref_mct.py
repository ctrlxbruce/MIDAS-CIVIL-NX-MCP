"""MIDAS Civil NX .mct of a PSC I-girder deck, for any span, written FROM the user's own 30 m model (ref_30m.mct = "30m span corrected.mct").

The reference file is the template: every command, its order, names, groups, load layout (type, direction, eccentricity), construction stages and load
combinations are taken from it. Only what depends on the span, the girder or the number of girders is written anew, with the same rule as in the reference.
One thing is different on purpose (user, 01-01-2027, with pictures): the deck stops at the girder ends. In the reference file the end strips run 900 mm past the girders.
For 30 m, 8.4 m deck, 3 girders, 1.8 m depth, 4 cables of 12 strands and flush=False (--as-given) the output is the reference itself, line by line.
Units of the file: kN, mm."""
import math, os, re
from psc_engine import *
HERE = os.path.dirname(os.path.abspath(__file__)); TEMPLATE = os.path.join(HERE, 'ref_30m.mct')
REF = dict(S=30.0, B=8.4, n=3, D=1.8, bt=.65, bb=.65, bw=.35, tf=.20, hb=.15, tb=.30, ts=.22, fck=45., nc=4, ns=12)       # the reference model
AREA = lambda d: math.pi*d*d/4
f = lambda v: '%.6g' % (0.0 if abs(v) < 1e-12 else v)

def rng(ids):
    """1 2 3 5 6 -> '1to3 5 6' as MIDAS writes it"""
    ids = sorted(set(ids)); o = []; s = p = ids[0]
    for v in ids[1:]+[None]:
        if v == p+1: p = v; continue
        o += [str(s)] if s == p else [str(s), str(p)] if p == s+1 else ['%dto%d' % (s, p)]; s = p = v
    return o

class Blocks:
    """the reference as a list of blocks: [command line without comment, head lines, data lines, tail lines]"""
    def __init__(g, path=TEMPLATE):
        g.b = []; cur = [None, [], [], []]; g.b.append(cur)
        for l in open(path, encoding='cp1252').read().replace('\r', '').split('\n'):
            if l.startswith('*'): cur = [l.split(';')[0].strip(), [l], [], []]; g.b.append(cur); continue
            plain = not l.strip() or l.lstrip().startswith(';')
            if plain and not cur[2]: cur[1].append(l)
            elif plain: cur[3].append(l)
            else: cur[2] += cur[3]+[l]; cur[3] = []           # a blank line inside the data stays inside
        while g.b[-1][3] and not g.b[-1][3][-1]: g.b[-1][3].pop()
    def get(g, key, case=None):
        """the block `key`; for the loads the block that follows *USE-STLD, case"""
        on = case is None
        for b in g.b:
            if case is not None and b[0] and b[0].startswith('*USE-STLD'): on = b[0].split(',', 1)[1].strip() == case
            elif b[0] == key and on: return b
        raise KeyError((key, case))
    def put(g, key, rows, case=None): g.get(key, case)[2] = list(rows)
    def text(g): return '\n'.join(l for b in g.b for p in b[1:] for l in p).rstrip('\n')+'\n'

# ------------------------------------------------------------------ geometry
def strips(S):
    """lines of the slab strips between the end strips, mm: from 2000 to S - 2000 with an odd number of equal spaces nearest to 2000 mm, so that the middle diaphragm stands between two strips as in the reference"""
    L = S - 4000.
    # Odd panels keep the centre diaphragm between strips. Avoid short
    # sliver elements where an end strip would coincide with a bearing.
    def compatible(count):
        width = L / count
        end_x = round(2000 - width/2 + 525) / 2
        return (end_x > 525 and abs(end_x-900) > 60 and
                2000 + round(width) > 3225 + 200)
    m = min((k for k in range(3, 61, 2) if compatible(k)),
            key=lambda k: (abs(L/k-2000), k))
    w = L/m
    a = [2000. + round(w*k) for k in range((m+1)//2)]
    return a + [S-x for x in reversed(a)], w
def end_strip(ln, w):
    """(line, width) of the end strip: from the girder end (525 mm) to the first 2 m strip, its line in its own middle. So the deck stops at the girder end, without an offset; in the reference file it runs 900 mm past the girder"""
    x = round(ln[0]-w/2+525)/2; return x, 2*(x-525)
def depth(S):
    """girder depth with the span / depth ratio of the reference, next 50 mm"""
    return round(math.ceil(round((S-1.8)/28.2*1.8/.05, 6))*.05, 2)
def centroid(s, half, Bc, ts):
    """composite centroid below the deck top, modulus ratio 1, mm: the origin MIDAS uses in *SECTION MANAGER-REBAR"""
    D = s['D']*1000; p = [(0, s['bt']*500), (s['tf']*1000, s['bt']*500), (s['tf']*1000+HTF*1000, half), (D-(s['tb']+s['hb'])*1000, half), (D-s['tb']*1000, s['bb']*500), (D, s['bb']*500)]; A = Bc*ts; Q = A*ts/2
    for (z1, w1), (z2, w2) in zip(p, p[1:]):
        h = z2-z1; a = (w1+w2)*h; A += a; Q += a*(ts+z1+h*(w1+2*w2)/(3*(w1+w2)))
    return Q/A
def width(s, half, z):
    """half width of the girder, mm, at depth z below its top"""
    D = s['D']*1000; p = [(0, s['bt']*500), (s['tf']*1000, s['bt']*500), (s['tf']*1000+HTF*1000, half), (D-(s['tb']+s['hb'])*1000, half), (D-s['tb']*1000, s['bb']*500), (D, s['bb']*500)]
    return next((w1+(w2-w1)*(z-z1)/max(z2-z1, 1e-9) for (z1, w1), (z2, w2) in zip(p, p[1:]) if z <= z2), s['bb']*500)
def girder_area(s, half):
    """area and outline of the girder alone, mm"""
    D, tf, h1, hb, tb = (v*1000 for v in (s['D'], s['tf'], HTF, s['hb'], s['tb'])); t, b = s['bt']*500, s['bb']*500; A = 2*(t*tf+(t+half)/2*h1+half*(D-tf-h1-hb-tb)+(half+b)/2*hb+b*tb)
    return A, 2*(t+b)+2*(tf+math.hypot(h1, t-half)+(D-tf-h1-hb-tb)+math.hypot(hb, b-half)+tb)

GEO = dict(off=.9, proj=.375, Ls=1.2, Lt=1.5, kb=.45)            # ends of the reference girder: 525, bearing 900, end block to 1725, web taper to 3225 mm
REFCASE = dict(Lee=30., B=8.4, n=3)
LOAD = dict(gc=25., wet=6.5, twc=.065, gwc=22., cub=1, row=.164, strict=0, stg=1, rmin=10., rmax=30., SV=1)       # weights of the reference (slab 250 mm x 26 kN/m3), its cable row, special vehicle
def flanges(P, D):
    """girder shapes to try: the 650 mm flanges of the reference first, wider only where a longer girder needs it (erection limits of IRC:112 cl. 11, or the stresses)"""
    L = P['Lee']-2*P['off']
    for bt, bb in ((.65, .65), (.75, .65), (.75, .75), (.85, .75), (.85, .85), (1.0, .85), (1.0, .95), (1.2, .95)):
        if D/bt <= 3.5 and L/bt <= 70/(D/bt)**(1/3): yield bt, bb
def choose(P, judge, D=None, ns=None, say=None):
    """(s, cab, DF, q): the reference girder for another span: same shape and span / depth ratio, 4 cables in one row (3 below 24 m, 5 where 4 are not enough), the fewest strands that pass every check of the engine; lowest concrete grade first"""
    D0 = D or depth(P['Lee'])
    for D in [D0] if D else [round(D0+.05*i, 2) for i in range(4)]:
        for fck in (45., 50., 55.):
            for bt, bb in flanges(P, D):
                s = dict(D=D, bt=bt, bb=bb, tb=.30, bw=.35, tf=.20, hb=.15, fck=fck); DF = None
                for nc in (3, 4) if P['Lee'] < 24 else (4, 5, 6):
                    for k in [int(ns)] if ns else range(7, 20):
                        c = dict(n1=nc, n2=0, ns=k)
                        if layout(unit(P, k), s, nc, 0) is None: continue
                        DF = DF or sharing(P, s); q = evaluate(P, s, c, DF)
                        if not judge(P, s, c, q): return s, c, DF, q
    raise SystemExit('no girder of the reference shape passes at this span and width; try more girders (--n) or another depth (--depth)')
WIDE = ((.75, 1.0, .20), (.85, 1.1, .20), (.85, 1.1, .25), (1.0, 1.25, .20), (1.0, 1.25, .25), (1.2, 1.45, .25))        # top flange (= end block), bulb at least 250 mm wider, bulb edge, m: the girder of the user's pictures first; haunch 1:1
def choose_wide(P, judge, D=None, ns=None):
    """(s, cab, DF): the girder of the user's pictures (30 m: 1.56 m deep, flange 750, web 300, end block 748, bulb 1000 mm, M50) fitted to the span: depth span / 19.2, next 20 mm, up to span / 18;
    4 cables as in the reference (3 below 24 m, more only where 4 are not enough), all stressed before the slab; the fewest strands that pass every check of the engine
    with the weights of the reference; wider flanges and M55 before a deeper girder"""
    S = P['Lee']; L = S-2*P['off']; D0 = round(math.ceil(S*.052/.02-1e-6)*.02, 2); n = 1 if D else max(1, int((S/18-D0)/.02+1e-6)+2)
    # Search beyond the span-based estimate on short decks. A prescribed
    # depth must never be increased behind the caller's back.
    if D is None:
        n = max(n, 1 + round((.90 - D0)/.02))
    for d in [D] if D else [round(D0+.02*i, 2) for i in range(n)]:
        for fck in (50., 55.):
            for bt, bb, tb in WIDE:
                if d/bt > 3.5 or L/bt > 70/(d/bt)**(1/3): continue
                if d <= .15 + HTF + (bb-.30)/2 + tb + 1e-9:
                    continue
                s = dict(D=d, bt=bt, bb=bb, tb=tb, bw=.30, tf=.15, hb=round((bb-.30)/2, 3), fck=fck); DF = sharing(P, s)
                for nc in (3, 4, 5) if S < 24 else (4, 5, 6, 7):
                    for k in [int(ns)] if ns else range(7, 20):
                        c = dict(n1=nc, n2=0, ns=k)
                        if not judge(dict(P, row=.1), s, c, evaluate(P, s, c, DF)): return s, c, DF
    raise SystemExit('no girder of this shape passes at this span and width; try more girders (--n), another depth (--depth) or --shape mct')
FIXED = ('Vb', 'VbL', 'hill', 'Hd', 'terr', 'Tup', 'Tdn', 'twc', 'gwc', 'wet', 'kb', 'off', 'proj', 'Ls', 'Lt', 'cub', 'row', 'stg', 'esv', 'strict')       # inputs that are part of the reference layout
def reference(o, defaults, judge, valid):
    """(P, s, cab, DF) for make_mct.pick: the girder of the pictures (shape wide), or with shape mct the girder of the reference file: itself for its own span and width, otherwise the same shape for the span asked for"""
    P = dict(defaults(), **GEO); P.update(LOAD); P.update(REFCASE); P.update({k: v for k, v in (('Lee', o.span), ('B', o.width), ('n', o.n)) if v is not None}); t = {k: float(v) for k, v in (t.split('=') for t in o.set)}
    D, ns = getattr(o, 'depth', None) or (1.8 if getattr(o, 'girder', None) else None), getattr(o, 'strands', None) or t.pop('ns', None)
    if set(t)-set(defaults()): raise SystemExit('unknown input: '+', '.join(sorted(set(t)-set(defaults()))))
    if set(t) & set(FIXED): raise SystemExit('%s: wind, temperature, wearing coat, girder ends and stressing order are part of the reference layout; change them in MIDAS, or edit ref_mct.py' % ', '.join(sorted(set(t) & set(FIXED))))
    P.update(t); P['n'] = int(P['n']); valid(P)
    if (getattr(o, 'shape', None) or 'wide') == 'wide' and not getattr(o, 'girder', None) and not getattr(o, 'as_given', False): P.pop('cub'); P.pop('row'); return (P, *choose_wide(P, judge, D, ns))
    site = {'zone', 'soil', 'Ieq', 'Req'}
    if all(abs(P[k]-v) < 1e-9 for k, v in REFCASE.items()) and not set(t)-site and D in (None, 1.8) and ns in (None, 12): return P, dict(REF), dict(n1=4, n2=0, ns=12), sharing(P, REF)
    return (P, *choose(P, judge, D, ns)[:3])
def cables(P, s, cab, q):
    """the three points of each cable as in the reference, top cable first: ends and midspan, level at midspan; (x from the girder end, y, depth below the deck top, level), mm"""
    if P['Lee'] == 30 and cab == dict(n1=4, n2=0, ns=12) and abs(s['D']-1.8) < 1e-9: return [[(0, 0, 600+350*i, False), (14475, 0, 1280+192*i, True), (28950, 0, 600+350*i, False)] for i in range(4)]         # the cables of the reference
    Lg = (P['Lee']-2*(P['off']-P['proj']))*1000; H = (s['D']+P['ts'])*1000; return [[(0., 0., H-e*1000, False), (Lg/2, 0., H-m*1000, True), (Lg, 0., H-e*1000, False)] for m, e in sorted(zip(q['mid'], q['end']), reverse=True)]
def build(P, s, cab, q, pts, tor, NL=None, flush=True):
    """everything the writer needs. s: girder (m), cab: n1, n2, ns; pts: cables as [(x, y, depth below deck top, fixed slope)] in mm from the girder end; tor: torsion() of make_mct"""
    R = {'flush': flush}; n = int(P['n']); S = P['Lee']*1000; B = P['B']*1000; Sg = B/n; D = s['D']*1000; ts = P['ts']*1000; he, hm = min(s['bt'], s['bb'])*500-1, s['bw']*500; nc = cab['n1']+cab['n2']
    R['same'] = abs(S-30000) < 1e-6 and abs(B-8400) < 1e-6 and n == 3 and nc == 4 and cab['ns'] == 12 and all(abs(s[k]-REF[k]) < 1e-9 for k in ('D', 'bt', 'bb', 'bw', 'tf', 'hb', 'tb', 'fck')) and abs(P['ts']-.22) < 1e-9
    if Sg/2 < 600: raise SystemExit('the overhang beside the outer girder must be at least 600 mm for the crash barrier line')
    ln, w = strips(S); k1 = min(range(1, max(2, (len(ln)-1)//2)), key=lambda k: abs(ln[k]/S-8/30)); z1 = ln[k1]                     # z1: end of the zone with section 1
    xe, we = end_strip(ln, w) if R['flush'] else (525., None); ex = [xe]+ln+[S-xe]; gx = sorted({525., 900., 1725., 3225., S/2, S-3225, S-1725, S-900, S-525}|set(ex)); Y = [Sg*g for g in range(n)]; lo, hi = -Sg/2, Y[-1]+Sg/2; ys = [lo, lo+450]+Y+[hi-450, hi]
    zt = ts+130; zb = zt-ts-(D-200); node = {}; at = {}
    def add(x, y, z): node[len(node)+1] = (x, y, z); return len(node)
    bot = {(g, e): add(x, Y[g], zb-300) for g in range(n) for e, x in enumerate((900., S-900))}; top = {(g, e): add(x, Y[g], zb) for g in range(n) for e, x in enumerate((900., S-900))}
    for j, y in enumerate(ys):
        for x in (gx if 2 <= j < 2+n else ex): at[j, x] = add(x, y, zt)
    for y in (hi, lo):
        for x in (900., S-900): add(x, y, zb-300)            # four free nodes, as in the reference
    ids = {'mid': 1, 'end': 2, 'dia': 5, 'slab': 7, 'left': 8, 'right': 9, 'em': [(10+2*g, 11+2*g) for g in range(n)], 'me': [(10+2*n+2*g, 11+2*n+2*g) for g in range(n)], 'mid2': 10+4*n}
    el = {}; line = [[] for _ in range(n)]; strip = []; dia = []
    def beam(m, sec, a, b): el[len(el)+1] = (m, sec, a, b); return len(el)
    def sec(g, a, b):
        c = (a+b)/2; c_ = min(c, S-c); L_ = c < S/2
        if c_ < 1725: return 2
        if c_ < 2000: return ids['em'][g][0] if L_ else ids['me'][g][1]
        if c_ < 3225: return ids['em'][g][1] if L_ else ids['me'][g][0]
        return 1 if c_ < z1 else ids['mid2']
    def edge(j, up):
        """strips of an overhang bay between the lines j and j + 1; the inner strips of the left overhang run the other way in the reference"""
        for i, x in enumerate(ex):
            t = 8 if i == 0 else 9 if i == len(ex)-1 else 7; a, b = at[j, x], at[j+1, x]; strip.append(beam(5, t, *((a, b) if up or t != 7 else (b, a))))
    edge(0, False); edge(1, False)
    for g in range(n):
        line[g] = [beam(1, sec(g, a, b), at[2+g, a], at[2+g, b]) for a, b in zip(gx, gx[1:])]
        if g == n-1: break
        for x in gx:
            if x in ex: strip.append(beam(5, 8 if x == ex[0] else 9 if x == ex[-1] else 7, at[2+g, x], at[3+g, x]))
            elif x in (900., S/2, S-900): dia.append(beam(1, 5, at[2+g, x], at[3+g, x]))
    edge(n+1, True); edge(n+2, True)
    R.update(P=P, s=s, cab=cab, q=q, pts=pts, tor=tor, S=S, B=B, n=n, Sg=Sg, D=D, ts=ts, he=he, hm=hm, ht=round(he-(he-hm)*275/1500, 1), nc=nc, ns=cab['ns'], ln=ln, w=w, z1=z1, we=we, gx=gx, ex=ex, ys=ys, Y=Y, node=node, at=at, bot=bot, top=top, el=el, line=line, strip=strip, dia=dia, ids=ids, zt=zt, zb=zb, H=D+ts, fck=int(s['fck']), stray=list(node)[-4:])
    R['NL'] = NL = lanes(P['B']-2*P['kb'])
    if abs(P['kb']-.45) > 1e-9: raise SystemExit('the reference layout has crash barriers of 450 mm')
    if NL > 4: raise SystemExit('decks with more than 4 lanes are not written in this layout')
    R['mid rows'] = fit(R, groups(Blocks())[1][0], R['hm']); R['hog'] = hog(R)
    R['st'] = stirrups(R); R['load'] = loads_(R); return R

# ------------------------------------------------------------------ stirrups and joint steel: those of the reference, closer or thicker only where the demand of this span needs it
KIND = ('end', 'taper', 'zone1', 'zone2')
GIVEN = {'end': (16, 90, 2815.4, 1.6), 'taper': (16, 90, 3217.6, 1.6), 'zone1': (16, 125, 3217.6, 1.5), 'zone2': (12, 125, 3217.6, 1.5)}          # diameter, pitch, longitudinal steel, joint steel / stirrup steel
def stirrups(R):
    q, o = R['q']['st'], {}; xs = [p['x']*1000+900 for p in q]; T = R['tor']
    def worst(k, a, b): v = [(p[k]) for p, x in zip(q, xs) if a-1 <= x <= b+1]; return max(v+[float(np.interp(x, xs, [p[k] for p in q])) for x in (a, b)])
    S = R['S']
    for k, (a, b), t in (('end', (900, 900), 4), ('taper', (1725, 3225), 5), ('zone1', (3225, R['z1']), 3), ('zone2', (R['z1'], S/2), 2)):
        d, p, lg, c = GIVEN[k]; nv, nj, lo = worst('Asw', a, b)+2*T[t][1], worst('Asi', a, b)+2*T[t][1], T[t][2]
        if k in ('end', 'taper'): nv = max(nv, 0 if k == 'end' else nv)
        have = lambda d_, p_: 2*AREA(d_)*1000/p_
        if not R['same']:
            c_ = [(d, p)]+[(d_, p_) for d_ in (12, 16) for p_ in (125, 110, 100, 90, 80, 75) if d_ >= d and p_ <= p]; c_ = [v for v in c_ if have(*v) >= nv-1]
            if not c_: raise SystemExit('%s: %.0f mm2/m of stirrups needed, more than 2 legs of 16 mm at 75 mm; take a deeper girder or a thicker web' % (k, nv))
            d, p = min(c_, key=lambda v: have(*v))
            while lg < lo-1: lg += 2*201.1
        js = have(d, p)*c; js = round(js) if R['same'] or js >= nj else 50*math.ceil(nj/50); o[k] = dict(d=d, p=p, long=round(lg, 1), js=js, need=nv, given=have(d, p), need_joint=nj, need_long=lo)
    return o

# ------------------------------------------------------------------ loads of the reference, kN/mm on each girder
def loads_(R):
    S, n, B, H = R['S']/1000, R['n'], R['B']/1000, R['H']/1000; NL = R['NL']; cd = lambda d: float(np.interp(B/d, [1, 2, 6], [2.2, 1.5, 1.3])); d0 = 3.52; c0 = float(np.interp(8.4/d0, [1, 2, 6], [2.2, 1.5, 1.3])); k = (H+1.5)*cd(H+1.5)/(d0*c0)*3/n; r5 = lambda v: round(v, 5); Sg = R['Sg']
    live = 1000*(NL//2)+554*(NL % 2); live *= {3: .9, 4: .8}.get(NL, 1)
    return dict(br=r5((.2*981+.05*554*(NL-2 if NL > 2 else 0))/(n*S)/1000),                # 20 % of Class 70R (+ 5 % of each further lane), cl. 211
        wl=r5(.00031*k), wt=r5(.00363*k), wu=r5(.00162*B/8.4*3/n), lwl=r5(.00011*3/n), lwt=r5(.00042*3/n),       # the reference values, changed with the exposed height (deck + 1.5 m) or the width
        ez=-(R['H']-1500)/2, wet=Sg*(R['ts']+30)*26e-9, wc=Sg*65*22e-9, cb=.008, ly=Sg/2-225, llm=round(.2*live/(n*(S-1.05))/1000, 4))

def spectrum(P):
    """*SFUNCTION for the zone, soil, importance and response reduction of P; zone IV, medium soil, 1.2 and 1 give the block of the reference"""
    from make_mct import ZONE, SOIL
    Z, zi, zn = ZONE[int(P['zone'])]; T1, cc, lo, si, sn = SOIL[int(P['soil'])]; v = lambda t: '%.9g' % round(Z/2*P['Ieq']/P['Req']*(2.5 if t <= T1 else cc/t if t <= 4 else lo), 9); fn = 'IRC6-ZONE-'+zn
    t = [0.0, T1]+[round(.06*i, 2) for i in range(101) if .06*i > T1+1e-9]; r = ['%18.6f, %13s' % (x, v(x)) if k % 2 == 0 else ', %10.6f, %13s' % (x, v(x)) for k, x in enumerate(t)]
    return fn, ['   FUNC=%s, 1, 0, 1, 9806, 0.05, "IRC:6-2017 Zone %s (Z=%.2f) Soil %s, I=%.2f, R=%.2f", 1.000000' % (fn, zn, Z, sn, P['Ieq'], P['Req']), '   IRC:SP:114-2018, %d, %d, 5, 1, %g, %g, 6,0 ' % (zi, si, P['Ieq'], P['Req'])]+[''.join(r[i:i+2]) for i in range(0, len(r), 2)]
def hog(R):
    """bars of the top rows: as in the reference; larger when the upward earthquake of a higher zone needs it (girder with slab, prestress after losses)"""
    from make_mct import hogging, ZONE
    P, s, q = R['P'], R['s'], R['q']; v = q['st'][-1]; Me = .45*ZONE[int(P['zone'])][0]/.24*P['Ieq']/1.2/P['Req']*(v['Msw']+v['Msl']+v['Mcb']+v['Mwc']); Ap = R['ns']*P['a1']; rows = R['mid rows']
    for d in (None, 16, 20, 25, 32):
        b = [(d if d and top(r) else int(r[1][1:]), r[2]+(r[4]-r[2])*k/max(r[0]-1, 1), r[3]+(r[5]-r[3])*k/max(r[0]-1, 1)) for r in rows for k in range(r[0])]; Mr = hogging(s, R['H']/1000, b, q['mid'], Ap, v['Pf']*1000/(len(q['mid'])*Ap*P['Ep']*1000), P['Ep'])/.86
        if Mr >= Me: break
    return dict(d=d, Me=Me, Mr=Mr, ok=Mr >= Me)
top = lambda r: r[3] < 560 and abs(r[2]-r[4]) > 50
# ------------------------------------------------------------------ ordinary bars
def groups(T):
    """bar rows of the reference by section: [(number, size, y1, z1, y2, z2)] at the ends I and J, z below the deck top, y from the girder axis"""
    o = {}; cur = None; raw = {}
    for l in T.get('*REBAR-PSC')[2]:
        m = re.search(r'SECT=(\d+)', l)
        if m: cur = int(m[1]); raw[cur] = []; continue
        raw[cur].append([x.strip() for x in l.split(',')])
    num = {}
    for l in T.get('*SECTION MANAGER-REBAR')[2]:
        m = re.search(r'SECT=(\d+)', l)
        if m: cur = int(m[1]); num[cur] = None; continue
        v = [x.strip() for x in l.split(',')]
        if num[cur] is None: num[cur] = [int(v[0]), int(v[1]), []]
        elif len(v) == 16: num[cur][2].append((int(v[4]), v[7]))
    for i, (a, b, g) in num.items():
        o[i] = []
        for e, gs in zip('IJ', (g[:a], g[a:a+b])):
            r = [v for v in raw[i] if v[0] == e]; k = 0; t = []
            for c, d in gs: p, q = r[k], r[k+c-1]; t.append((c, d, float(p[4])-1400, float(p[6]), float(q[4])-1400, float(q[6]))); k += c
            o[i].append(t)
    return o
def fit(R, rows, half):
    """a bar pattern of the reference put into another girder: top rows stay, web rows fill the web at 220 mm, bottom rows go down with the soffit; flange rows follow the flange width at the same spacing"""
    s, dD = R['s'], R['H']-2020.; o = []
    for c, d, y1, z1, y2, z2 in rows:
        if abs(y1-y2) < 20 and abs(z2-z1) > 400:                 # web bars of one side
            z2n = z2+dD; k = max(2, int(round((z2n-z1)/220))+1); y = math.copysign(min(abs(y1), half-45), y1); o.append((k, d, y, z1, y, z2n)); continue
        low = (z1+z2)/2 > 1550; z = [v+(dD if low else 0) for v in (z1, z2)]; zz = (z1+z2)/2; b = s['bb'] if zz > 1715 else s['bt'] if zz < 432 else None; k = (b*500-40)/285 if b else 1.0; y = [v*k for v in (y1, y2)]
        lim = half-45 if b is None and abs(y1) > 240 else None
        if lim: y = [math.copysign(min(abs(v), max(lim, 100)), v) for v in y]
        if not R['same'] and z[0] > R['ts']: y = [math.copysign(min(abs(v), width(s, half, u-R['ts'])-45), v) for v, u in zip(y, z)]
        if R.get('hog') and R['hog']['d'] and top((c, d, y[0], z[0], y[1], z[1])): d = 'P%d' % R['hog']['d']
        m = c if c < 3 or k <= 1.001 else int(math.ceil((y[1]-y[0])/((y2-y1)/(c-1))-1e-6))+1; o.append((m, d, y[0], z[0], y[1], z[1]))
    return o
def rebar(R, T):
    """rows of *REBAR-PSC, *DGN-REBAR-PSC and *SECTION MANAGER-REBAR for every girder section"""
    G = groups(T); n, c0 = R['n'], R['Sg']/2; st = R['st']; ids = R['ids']; A, D_, M = [], [], []; R['bars'] = {}
    zone = {1: 'zone1', 2: 'end', ids['mid2']: 'zone2'}; he, ht, hm = R['he'], R['ht'], R['hm']; em, me = G[3][0], G[4][0]
    lay = {1: (G[1][0], hm, hm), 2: (G[2][0], he, he), 3: (em, he, hm), 4: (me, hm, he)}
    for g in range(n): lay[ids['em'][g][0]] = (em, he, ht); lay[ids['em'][g][1]] = (em, ht, hm)
    for g in range(n): lay[ids['me'][g][0]] = (me, hm, ht); lay[ids['me'][g][1]] = (me, ht, he)
    lay[ids['mid2']] = (me, hm, hm); num = lambda v: f(round(v, 2))
    for i, (pat, h1, h2) in lay.items():
        t = st[zone.get(i, 'taper')]; aw = '%.1f' % (2*AREA(t['d'])); leg = '%.1f' % AREA(t['d']); p = '%d' % t['p']; lg = f(t['long']); E = [fit(R, pat, h) for h in (h1, h2)]; R['bars'][i] = E
        head = ['   SECT=%d, YES, NO, NO' % i, '        YES, %s, 90, %s, NO, , , , , , YES, %s, %s, %s, YES, %s, %s, YES, 45, YES' % (p, aw, p, leg, lg, p, aw)]
        row = lambda e, rows: ['        %s, %s, 1, 1, %s, 0, %s, 0, 1' % (e, d, num(c0+y1+(y2-y1)*k/max(c-1, 1)), num(z1+(z2-z1)*k/max(c-1, 1))) for c, d, y1, z1, y2, z2 in rows for k in range(c)]
        A += head+row('I', E[0])+row('J', E[1]); D_ += head+row('I', E[0])+row('J', E[0])
        M += ['   SECT=%d, YES, YES, NO, 1, NO, 0, 0' % i, '   %d, %d' % (len(E[0]), len(E[1]))]
        for rows, h in zip(E, (h1, h2)):
            z0 = centroid(R['s'], h, R['Sg'], R['ts'])
            for c, d, y1, z1, y2, z2 in rows: M += ['   1, 0, 0, 0, %d, 0, YES, %s, 0, 1, 1, 0, 0, 0, 0, 0' % (c, d), '   %s, %s, 0, 0, %s, %s, 0' % (num(y1), num(z0-z1), num(y2), num(z0-z2)), '   1, 1019.15, 56.5343']
        M += ['   YES, %s, 90, %s, NO, 125, 90, 184, 9000, 1, YES, %s, %s, %s, YES, %s, %s, YES, 45, YES, 0, 0, 0, 0, 0' % (p, aw, p, leg, lg, p, aw)]*2
    return A, D_, M

# ------------------------------------------------------------------ lanes and moving cases
def traffic(R):
    """lanes as in the reference: L set at the kerb of the last girder (eccentricity + on its elements), R set at the kerb of the first girder (-). Distances from the kerb: Class A 1300 mm and then every 3500 mm, 70R 2650 mm; special vehicle 300 mm off the middle"""
    NL, n, Sg, B = R['NL'], R['n'], R['Sg'], R['B']; last = Sg/2-450; CA = [1300+3500*i for i in range(NL)]; mixed = []; nR = 0
    if NL >= 3: mixed = [6395+3500*i for i in range(NL-2)]; nR = NL//2
    o = []; case = []; mix = []; e = lambda d: f(round(d-last, 3)) ; no = [0]
    def name(t): no[0] += 1; return '%s %s%d' % (t, '' if t == 'SV' else 'L', no[0])
    ca, sr, mx, r2 = {}, {}, {}, {}
    for side in 'LR':
        ca[side] = [(name('CA'), d) for d in CA]; sr[side] = [(name('70R'), 2650)]
        if nR > 1: r2[side] = [(name('70R'), 2650+3990)]
        if mixed: mx[side] = [(name('CA'), d) for d in mixed]
    sv = {side: [(name('SV'), (B-900)/2-300)] for side in 'LR'}
    W = {'CA': 1800, '70R': 1930, 'SV': 1800}; imp = {'CA': impact('A', R['S']/1000-1.8), '70R': impact('RW', R['S']/1000-1.8), 'SV': .0001}
    def lane(nm, side, d):
        t = nm.split()[0]
        distance = R.get('lane_' + t.lower(), d-last)
        o.append((nm, W[t], R['line'][-1] if side == 'L' else R['line'][0],
                  round(distance if side == 'L' else -distance, 3), imp[t]))
    for side in 'LR': [lane(nm, side, d) for nm, d in sr[side]+r2.get(side, [])]
    for side in 'LR': [lane(nm, side, d) for nm, d in ca[side]]
    for side in 'LR': [lane(nm, side, d) for nm, d in mx.get(side, [])]
    for side in 'LR': [lane(nm, side, d) for nm, d in sv[side]]
    case += [('CA '+k, NL, 'Class A', [v for v, _ in ca[k]]) for k in 'LR']+[('70R '+k, 1, 'Class 70R', [v for v, _ in sr[k]]) for k in 'LR']+[('SV '+k, 1, 'Special Vehicle', [v for v, _ in sv[k]]) for k in 'LR']
    for k in 'LR':
        if mx: case.append(('CA M '+k, 1 if NL == 3 else NL-2, 'Class A', [v for v, _ in mx[k]])); mix.append(('LL-MIX '+k, [('70R '+k, lane_red(NL)), ('CA M '+k, lane_red(NL))]))
        if r2: case.append(('70R 2 '+k, 1, 'Class 70R', [v for v, _ in r2[k]])); mix.append(('LL-2x70R '+k, [('70R '+k, lane_red(4)), ('70R 2 '+k, lane_red(4))]))
    return o, case, mix

# ------------------------------------------------------------------ the file
def wrap(tokens, first, cont, limit, end=''):
    """long lists broken with a back slash as MIDAS does"""
    o = []; l = first
    for i, t in enumerate(tokens):
        if len(l)+len(t)+1 > limit: o.append(l+'\\'); l = cont
        l += t+('' if i == len(tokens)-1 else ' ')
    return o+[l+end]
def group(name, nodes, els):
    """one line of *GROUP; the node and element lists run on over the line breaks"""
    t = [v+' ' for v in rng(nodes)]; t[-1] = t[-1].strip()+', '; u = [v+' ' for v in rng(els)]; u[-1] = u[-1].strip()+', '; o = []; l = '   %s, ' % name
    for v in t+u+['0']:
        if len(l)+len(v.rstrip()) > 79: o.append(l+'\\'); l = '        '
        l += v
    return o+[l]
def header(R):
    P, s, st, K = R['P'], R['s'], R['st'], R['load']; a = ';  '
    return [a+'PSC I-girder deck, span %g m joint to joint, %g m wide, %d girders; written by ref_mct.py with the 30 m reference model as template' % (P['Lee'], P['B'], R['n']),
        a+'Deck flush with girder ends. See load blocks for applied eccentricities, project inputs and combinations.',
        a+'Span-dependent geometry, cables, bars, vehicle impact, braking, thermal profiles and creep sizes.',
        a+'Changed with the span: nodes, strips, girder section, cables, bars, impact 4.5/(6+L), braking 20 %, seismic live load mass, wind (values of the reference x exposed height), gradient heights, creep sizes.',
        a+'Stirrups 2 legs: end %d at %d, taper %d at %d, zone 1 %d at %d, middle %d at %d mm; joint steel %d / %d / %d mm2/m.' % (*(st[k][v] for k in KIND for v in 'dp'), max(st['end']['js'], st['taper']['js']), st['zone1']['js'], st['zone2']['js'])]
def write(R, project=None):
    """the text of the file"""
    T = Blocks(); P, s, n, S, D, ts, Sg = (R[k] for k in ('P', 's', 'n', 'S', 'D', 'ts', 'Sg')); ids, line, K, st = R['ids'], R['line'], R['load'], R['st']; gel = [e for g in line for e in g]; same = R['same']; N_ = lambda v: f(round(v, 3))
    if project: T.put('*PROJINFO', ['   PROJECT='+project])
    if not same: h = T.b[0][1]; i = next(i for i, l in enumerate(h) if 'Date' in l); h[i:i+1] = header(R)
    # The template keeps four unconnected points for legacy replay.
    nodes = R['node']
    if R.get('reviewed'):
        nodes = {i: pt for i, pt in nodes.items() if i not in R['stray']}
    T.put('*NODE', ['%6d, %s, %s, %s' % (i, *map(f, p)) for i, p in nodes.items()]); T.put('*ELEMENT', ['%6d, BEAM  , %4d, %5d, %5d, %5d,     0,     0' % (i, *e) for i, e in R['el'].items()])
    # groups, as in the reference: with the 1725 mm nodes of the girders in "CS-3. Cross beam", with the 3225 mm nodes and without the bearing nodes in "CR beam. moving"
    at, ex, gl = R['at'], R['ex'], range(2, 2+n); sn = [at[j, x] for j in range(len(R['ys'])) for x in ex]; bear = list(R['bot'].values())+list(R['top'].values()); gn = [at[j, x] for j in gl for x in R['gx']]
    T.put('*GROUP', group('CS-1.Superstructure', bear+gn, gel)+group('CS-3. Cross beam', bear+sn+[at[j, 1725.] for j in gl], R['strip'])+group('CS-2. Diapgharm', [at[j, x] for j in gl for x in (900., S/2, S-900)], R['dia'])+group('CR beam. moving', sn+[at[j, 3225.] for j in gl], R['strip']))
    if R['nc'] != 4: r = T.get('*LOAD-GROUP')[2]; i = r.index(' PS-1'); r[i:i+4] = [' PS-%d' % (c+1) for c in range(R['nc'])]
    fck = R['fck']
    if fck != 45:
        m, e = 'M%d' % fck, 22*((fck+10)/12.5)**.3; sub = lambda k, a: T.put(k, [l if 'M45' not in l else re.sub(r'\bM45\b', m, l).replace(*a) if a else re.sub(r'\bM45\b', m, l) for l in T.get(k)[2]])
        sub('*MATERIAL', ('34.312', '%.5g' % e)); sub('*TDM-TYPE', ('0.045', f(fck/1000))); sub('*TDM-ELAST', ('0.055', f((fck+10)/1000))); sub('*TDM-LINK', None); sub('*DGN-MATL', ('0.0315', f(.0007*fck)))
    fn, rows = spectrum(P)
    if fn != 'IRC6-ZONE-IV' or [P[k] for k in ('soil', 'Ieq', 'Req')] != [2, 1.2, 1]: T.put('*SFUNCTION', rows); T.put('*SPLDCASE', [l.replace('IRC6-ZONE-IV', fn) for l in T.get('*SPLDCASE')[2]])
    # sections
    web = D-1000*(s['tb']+s['hb']+HTF+s['tf']); A_ = ', '.join(N_(v) for v in (s['tf']*1000, HTF*1000, 0, 0, web, s['hb']*1000, 0, 0, s['tb']*1000)); size = lambda h: ['       0, '+A_, '       %s, %s, 0, 0, %s, 0, 0' % (N_(h), N_(s['bt']*500), N_(s['bb']*500)), '       '+A_, '       %s, %s, 0, 0, %s, 0, 0' % (N_(h), N_(s['bt']*500), N_(s['bb']*500))]
    flag = '       , , NO, NO, NO, NO, NO, NO, NO, NO, NO'; b, t = N_(Sg), N_(ts); he, ht, hm = R['he'], R['ht'], R['hm']
    comp_ = lambda i, nm, h: ['%5d, COMPOSITE , %-18s, CT, 0, 0, 0, 0, 0, 0, YES, NO, NO, CI' % (i, nm), flag, *size(h), '       %s, 1, 0,   %s, %s, 0,   1, 1, 0.2, 0.2, 1, NO, , ' % (b, b, t)]
    tap = lambda i, nm, h1, h2: ['%5d, TAPERED   , %-18s, CT, 0, 0, 0, 0, 0, 0, 0, 0, YES, NO, NO, CPCI, 1, 1, CMP-CI' % (i, nm), '       1, 0,   %s, %s, 0,   1, 1, 0.2, 0.2, 1, NO, ,, YES, %s, %s' % (b, t, b, b), flag, *size(h1), *size(h2), '']
    old = T.get('*SECTION')[2]; i5 = next(i for i, l in enumerate(old) if l.startswith('    5,')); rect = old[i5:i5+5]; rect[0] = rect[0].replace('-220', N_(-ts)).replace('1600', N_(D-200)); w7 = N_(round(R['w'])); rect[2] = rect[2].replace('220, 2000', '%s, %s' % (t, w7))
    for i in (1, 3, 4): rect[i] = rect[i].replace(', 220,', ', %s,' % t)
    if R['flush']:
        for i, c in ((3, 'LT'), (4, 'RT')): assert c+', 0, 0, 1, -212.5, 0, 0' in rect[i] and '1375' in rect[i]; rect[i] = rect[i].replace(c+', 0, 0, 1, -212.5, 0, 0', 'CT, 0, 0, 0, 0, 0, 0').replace('1375', N_(R['we']))
    sec = comp_(1, 'Mid Section', hm)+comp_(2, 'End- Section', he)+tap(3, 'End-Mid', he, hm)+tap(4, 'Mid-End', hm, he)+rect; girder = [1, 2, 3, 4]
    for g in range(n): a, c = ids['em'][g]; sec += tap(a, 'End-Mid%d' % (2*g+1), he, ht)+tap(c, 'End-Mid%d' % (2*g+2), ht, hm); girder += [a, c]
    for g in range(n): a, c = ids['me'][g]; sec += tap(a, 'Mid-End%d' % (2*g+1), hm, ht)+tap(c, 'Mid-End%d' % (2*g+2), ht, he); girder += [a, c]
    sec += comp_(ids['mid2'], 'Mid Section', hm); girder.append(ids['mid2']); T.put('*SECTION', sec); T.put('*DGN-SECT', sec)
    c = T.get('*SECT-COLOR')[2][0][5:]; T.put('*SECT-COLOR', ['%5d' % (i+1)+c for i in range(ids['mid2'])]); c = T.get('*COMP-GEN-SECT-PSC-DESIGN')[2][0][6:]; T.put('*COMP-GEN-SECT-PSC-DESIGN', ['%6d' % i+c for i in girder])
    if not same:
        a, d, m = rebar(R, T); T.put('*REBAR-PSC', a); T.put('*DGN-REBAR-PSC', d); T.put('*SECTION MANAGER-REBAR', m); T.put('*SECTION MANAGER-REBAR DESIGN', m)
    # cables
    nc = R['nc']; order = [0, n-1, *range(1, n-1)] if n > 1 else [0]; nm = lambda g, i: 'STR%s%d%s_001' % ('.' if g == 1 else '-', g+1, 'ABCDEFGH'[i])
    T.put('*TENDON-GROUP', [' PS%d' % (i+1) for i in range(nc)]); r = T.get('*TDN-PROPERTY')[2]; area = R['ns']*P['a1']; r[0] = r[0].replace('1664.4, 90', '%s, %s' % (f(area), N_(unit(P, R['ns'])['phi']*1000))); pro, force = [], []
    for g in order:
        for i, pt in enumerate(R['pts']):
            pro += ['   NAME=%s, Tendon, BEAM, %s, 0, 0, SPLINE, 2D' % (nm(g, i), ' '.join(rng(line[g]))), '        PS%d, USER, 0, 0, NO, , 0, 0' % (i+1), '        ELEMENT, END-I, %d, I-J' % line[g][0], '        0, NO, 0, 0']
            yp = pt if any(abs(p[1]) > 1e-6 for p in pt) else (pt[0], pt[-1]); pro += ['        Y=%s, %s, NO, 0, 0, NONE, , , , NO' % (N_(p[0]), N_(p[1])) for p in yp]+['        Z=%s, %s, %s, 0, 0, NONE, , , , NO' % (N_(p[0]), N_(-p[2]), 'YES' if p[3] else 'NO') for p in pt]
            force.append(' %s, FORCE, BOTH, %s, %s, 0, PS-%d' % (nm(g, i), *(('%.1f' % (P['jack']*P['fpk']*area/1000)),)*2, i+1))
    T.put('*TDN-PROFILE', pro); T.put('*TDN-PRESTRESS', force, 'PREST.-LOAD.2')
    # bearings: the fixed girder first, then those after it, then those before it; on the free end the other way round
    bo, to = R['bot'], R['top']; m = (n-1)//2; o = [(g, 0) for g in [m, *range(m+1, n), *range(m)]]+[(g, 1) for g in [m, *range(m), *range(m+1, n)]]
    T.put('*CONSTRAINT', ['   1to%d, 1111111, SUPPORT' % (2*n)]); T.put('*ELASTICLINK', ['%6d, %5d, %5d, GEN  ,     0, NO, NO, NO, NO, NO, NO, 1e+06, %s, %s, 100000, 100000, 100000, NO, 0.5, 0.5, ELASTIC' % (i+1, to[k], bo[k], '1e+06' if k[0] == m else '0.1', '0.1' if k[1] else '1e+06') for i, k in enumerate(o)])
    T.put('*RIGIDLINK', ['%6d, 111111, %d, RIGID' % (at[2+g, (900., S-900)[e]], to[g, e]) for g in range(n) for e in (0, 1)])
    # loads
    for c_, t_, g_ in (('Temp. Rise', 25, 'temp rise'), ('Temp. Fall', -25, 'temp fall')): T.put('*ELTEMPER', ['%6d, %d, %s' % (e, t_, g_) for e in gel], c_)
    H = R['H']; h1, h2, h3 = min(.3*H, 150), max(min(.3*H, 250), 100), min(.3*H, 150); v1, v2 = min(.2*H, 250), min(.25*H, 250); up = [(0, 17.8), (h1, 4), (h1+h2, 0), (H-h3, 0), (H, 2.1)]; dn = [(0, -10.6), (v1, -.7), (v1+v2, 0), (H-v1-v2, 0), (H-v1, -.8), (H, -6.6)]
    for c_, pt, g_ in (('+ve TPG', up, '+ve tpg'), ('-ve TPG', dn, '-ve tpg')): T.put('*BSTEMPER', [l for e in gel for l in ['  %d, LZ, Top, %d, %s, YES' % (e, len(pt)-1, g_)]+['    ELEMENT,  0, 0, 0, 0, 0, 3, %s, 3, %s, %s, %s' % (N_(a), N_(b_), f(x), f(y)) for (a, x), (b_, y) in zip(pt, pt[1:])]], c_)
    def ul(case, d, w, g_, ecc='NO, LY, , , ', els=None): T.put('*BEAMLOAD', ['%6d, BEAM   , UNILOAD, %s, NO , %s, 0, %s, 1, %s, 0, 0, 0, 0, %s, NO, 0, 0, NO, ' % (e, d, ecc if isinstance(ecc, str) else ecc[e], f(w), f(w), g_) for e in els or gel], case)
    gz = lambda t_, a, v: 'YES, %d, %s, %s, %s, NO' % (t_, a, N_(v), N_(v))
    ul('Braking', 'GX', K['br'], 'LL', gz(0, 'LZ', 1200)); ul('Longitudnal Wind Load (Str.)', 'GX', K['wl'], 'LL'); ul('Transverse Wind Load (Str.)', 'GY', K['wt'], 'LL', gz(1, 'GZ', K['ez'])); ul('Uplift Wind Load (Str.)', 'GZ', K['wu'], 'LL', gz(1, 'GZ', -D))
    ul('Longitudnal Wind Load (LL)', 'GX', K['lwl'], 'LL', gz(1, 'GZ', 1500)); ul('Transverse Wind Load (LL)', 'GY', K['lwt'], 'LL', gz(1, 'GZ', 1500)); ul('WET CONC.', 'GZ', -K['wet'], 'wet conc.'); ul('SIDL WC.1', 'GZ', -K['wc'], 'SIDL WC')
    ecc = {e: gz(0, 'LY', -K['ly']) for e in line[0]}; ecc.update({e: gz(0, 'LY', K['ly']) for e in line[-1]}); ul('SIDL CB.1', 'GZ', -K['cb'], 'SIDL CB', ecc, line[0]+line[-1]); ul('LL Seis Mass', 'GZ', -K['llm'], 'LL')
    # stages: the same, with one stressing step for each cable
    if nc != 4:
        dt = .2 if nc < 5 else math.floor(90/nc)/100; tm = ['%g' % round(dt*(i+1), 2) for i in range(nc)]; r = T.get('*STAGE')[2]
        for i, l in enumerate(r):
            if l.strip().startswith('STEP='): r[i] = '  STEP='+', '.join(tm)
            if 'PS-1' in l: r[i] = '  ALOAD=DL, FIRST, '+', '.join('PS-%d, %s' % (k+1, v) for k, v in enumerate(tm))
    # creep: notional size of each section, the value of the reference x (2A/u of this girder) / (2A/u of the reference girder)
    def ratio(h, h0): a, u = girder_area(s, h); a0, u0 = girder_area(REF, h0); return (a/u)/(a0/u0)
    em, me = ids['em'], ids['me']; h0 = {1: (310.032, hm, 175), ids['mid2']: (310.032, hm, 175), 2: (552.902, he, 324), 3: (365, (he+hm)/2, 249.5), 4: (365, (he+hm)/2, 249.5)}
    for g in range(n): h0[em[g][0]] = h0[me[g][1]] = (463.3, (he+ht)/2, 310.35); h0[em[g][1]] = h0[me[g][0]] = (385.2, (ht+hm)/2, 235.85)
    seq = [1, 14, 19, 22, 12, 17, 3, 10, 15, 20, 4, 13, 18, 2, 11, 16, 21] if n == 3 else girder; slab = 2*Sg*ts/(2*(Sg+ts)); cs = []
    for i in seq: v, h, hr = h0[i]; v = '%.6g' % (v*ratio(h, hr)) if not same else f(v); cs += ['   SEC=%d, CS-1, NORMAL, %s' % (i, 'NO' if i in (1, 2, ids['mid2']) else 'YES'), '       1, ELEM, , CS-1, 28, 1, 1, 1, 1, 1, 1, 1, 1, %s, 0, 0' % v, '       2, MATL, 4, CS-3, 14, 1, 1, 1, 1, 1, 1, 0, 1, %s, 0, 0' % f(slab)]
    T.put('*CPOSECT4CS', cs)
    # live load
    lane, case, mix = traffic(R); o = []
    for nm_, w_, els, e_, im in lane:
        o.append('   NAME=%s, CROSS, CS-3. Cross beam, 0, 0, BOTH, %d, 0, NO, 0' % (nm_, w_)); c = ['%5d, %s, 0, %s, 0, NO' % (e, f(e_), '%.3g' % im if im > .001 else f(im)) for e in els]; o += ['        '+', '.join(c[i:i+2]) for i in range(0, len(c), 2)]
    T.put('*LINELANE(ID)', o); T.put('*MVLDCASE(ID)', [l for i, (a, k, v, ls) in enumerate(case) for l in ('   NAME=%s, NO, 1, 1, 0.9, 0.8, 2, , NO, , , 0, 1, %d' % (a, i+1), '        1, 0, %d, %s, %s' % (k, v, ', '.join(ls)))])
    if mix:
        r = T.get('*LOADCOMB')[2]; i = next(i for i, l in enumerate(r) if 'NAME=LL-NORM' in l); r[i+1] += ', CBC, '+', 1, CBC, '.join(a for a, _ in mix)+', 1'; r[i:i] = [l for a, c in mix for l in ('   NAME=%s, CONC, STRENGTH, 0, 0, , 0, 0, 0, 1' % a, '        '+', '.join('MV, %s, %g' % k for k in c))]
        for b_ in T.b:
            if b_[0] == '*PERFORM-ANAL-ENTRY': b_[2][0] = b_[2][0].rsplit(', 6', 1)[0]+', 6'+''.join(', %d' % k for k in range(7, len(case)+1))
    # design
    T.put('*PSC-DGN-OPTION', ['   %s, 3, 3' % ' '.join(rng(gel))]); T.put('*PSC-PRINT-OPT', ['   %s, 3, 3, 3, 3, 3, 3, 3, 3' % ' '.join(rng(line[-1]))]); T.put('*PSC-EXPOSURE_CLASS', ['   %s, YES, 0, 0, 0, 0' % ' '.join(rng(gel))]); o = []
    kind = lambda e: {1: 'zone1', ids['mid2']: 'zone2'}.get(R['el'][e][1], 'end')
    js = {'zone2': st['zone2']['js'], 'zone1': st['zone1']['js'], 'end': max(st['end']['js'], st['taper']['js'])}
    for k in ('zone2', 'end', 'zone1'):
        l = ''; tk = [v for g in line for v in rng([e for e in g if kind(e) == k])]; rows = []
        for v in tk:
            if len(l)+len(v) > 30: rows.append(l); l = ''
            l += v+' '
        rows.append(l.strip()); o += ['   %s, YES, 2, 2, 90, 90, %d, %d, 0.55, 0.55' % (l, js[k], js[k]) for l in rows]
    T.put('*PSC-SHEAR-CONNECTOR', o); o = []
    for g in range(n):
        o += ['   NAME=G%d, NO, 0' % (g+1), '        YES, %s' % f(S-1050)]; l = ''
        for i, e in enumerate(line[g]):
            v = '%d, 0, 0' % e+(', ' if i < len(line[g])-1 else '')
            if len('        '+l+v) > 79: o.append('        '+l.rstrip(', ')); l = ''
            l += v
        o.append('        '+l)
    T.put('*SPAN-INFO', o); r = T.get('*DIAGRAM-GROUP')[2]; r[-1] = '    %d' % next(e for e in line[-1] if R['node'][R['el'][e][3]][0] == S/2)
    if R.get('reviewed'):
        from reviewed_loads import apply_profile
        apply_profile(T, R)
    return T.text()
