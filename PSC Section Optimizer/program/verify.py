"""Recalculates the workbook in Excel and compares it with the engine: all options, all positions, and again with changed inputs.
python verify.py [workbook] [--save]   (--save stores the calculated values in the file)"""
import sys, os, json, atexit
import win32com.client
from psc_engine import *
HERE = os.path.dirname(os.path.abspath(__file__)); path = next((a for a in sys.argv[1:] if not a.startswith('--')), os.path.join(HERE, '..', 'PSC_Section_Optimization.xlsx'))
R = json.load(open(os.path.join(HERE, 'results', os.path.basename(path)[:-5]+'.json'))); P0, opts, km = R['P'], R['options'], R['rows']
x = win32com.client.DispatchEx('Excel.Application'); atexit.register(x.Quit); x.DisplayAlerts = False
w = x.Workbooks.Open(os.path.abspath(path), UpdateLinks=0); x.CalculateFullRebuild()
def grid(n): s = w.Worksheets(n).UsedRange; return s.Value
MAP = dict(P1i='P1i', y1='y1', Msw='Msw', Msl='Msl', Mcb='Mcb', Mwc='Mwc', t_b='tb1', t_t='tt1', d_b='db', d_t='dt', P1f='P1f', P2f='P2f', pb='pb', pt='pt', ML='ML', VL='VL', MS='MS', VS='VS', nb='nb', nt='nt', qp='c7v', cb=None, cs='c10v', qc='c11v', MEd='c12v', MRd='MRd', zl='zl', VEd='VEd', Vp='Vp', Vn='Vn', z='z', Vm45='c14l', cot='cot', nl='nl', MRc='c19l', Asw='c15v', vi='c16v', Asi='c17v')
GEN = dict(A='Am', yb='ybm', I='Im', Ac='Acm', yc='ycm', Ic='Icm', be='be', h0='h0', ecs='ecs', wsw='wsw', wsl='wsl', wcb='wcb', wwc='wwc', Pd='Pd', Mx='Mx', dsb='dsb', dst='dst', Fd='Fd', defl='w3', camb='camb', vol='vol', wst='wst', cost='cost', ratio='ratio')
nc = 0; worst = (0, ''); bad = []
def cmp(a, b, t, tol=1e-3):
    global nc, worst
    nc += 1; d = abs(a-b)/max(abs(a), abs(b), .05) if isinstance(a, (int,float)) and not isinstance(a, bool) else 9
    if d > worst[0]: worst = (d, t)
    if d > tol: bad.append((t, a, b))
def compare(P, tag):
    """engine at the workbook's sections against the calculated cells"""
    G = {n: grid(n) for n in ('Sections','Midspan','Support','Web Taper','Along Span')}; sec = G['Sections']; cel = lambda n, k, c: G[n][k-1][c]
    base = int(w.Worksheets('Input').Range('in_base').Value)-1; sel = int(w.Worksheets('Input').Range('in_sel').Value)-1
    for i in range(7):
        K = km['K']; g = lambda k: sec[K[k]-1][3+i]; j = (sel if i == 6 else i); src = opts[base if j == 5 else j]; src = src if src['ok'] else min((q for q in opts if q['ok']), key=lambda q: q['cost'])
        s = {k: g(k) for k in ('D','bt','bb','tb','bw','tf','hb','fck')}; cab = {k: int(g(k)) for k in ('n1','n2','ns')}; q = evaluate(P, s, cab, src['DF'])
        ld = layout(unit(P, cab['ns']), s, cab['n1'], cab['n2'], full=True)
        if ld: cmp(g('w12'), ld[3], (tag, i, 'clear gap'), 1e-4)
        if not q.get('st'):
            if g('wall') == 'OK': bad.append((tag, i, 'layout'))
            (i == 5 or tag == 'as delivered') and print(tag, 'column', i+1, 'cables do not fit: Excel', g('wall'), '| engine', q['fail']); continue
        for a, b in GEN.items(): cmp(g(b), q[a], (tag, i, a))
        for h in (0,1):
            for z in range(3): cmp(g('t%d%s' % (h, 'bts'[z])), q['tg'][h][z], (tag, i, 'tg', h, z))
        W = [('Support','RS',0),('Web Taper','RT',1),('Midspan','RM',5)] if i < 6 else [('Along Span','RA',k) for k in range(6)]; fl = []
        for n, rk, st in W:
            c = 3+i if i < 6 else 3+st; e = q['st'][st]
            for a, b in MAP.items():
                if b: cmp(cel(n, km[rk][b], c), e[a], (tag, i, n, st, a))
            cmp(cel(n, km[rk]['c6v'], c), min(e['fr'], e['fs']), (tag, i, n, st, 'freq')); cmp(cel(n, km[rk]['c8v'], c), min(e['rr'], e['rs'], e['tt']), (tag, i, n, st, 'rare')); cmp(cel(n, km[rk]['c9v'], c), max(e['cb'], e['ct']), (tag, i, n, st, 'comp')); fl.append(cel(n, km[rk]['all'], c))
        ok = all(f == 'OK' for f in fl) and g('wall') == 'OK'
        if ok != q['ok'] and not (ok and i < 6): bad.append((tag, i, 'verdict', fl, g('wall'), q['fail']))     # options show 3 of 6 positions
        if i in (5, 6) or tag == 'as delivered': print(tag, 'column', i+1, 'Excel', 'OK' if ok else 'NOT OK', '| engine', 'OK' if q['ok'] else q['fail'][:2])
def errors(tag):
    """error values anywhere in the workbook"""
    out = []
    for sh in w.Worksheets:
        v = sh.UsedRange.Value; v = v if isinstance(v, tuple) else ((v,),)
        out += [(tag, sh.Name, r+1, c+1) for r, row in enumerate(v) for c, k in enumerate(row) if isinstance(k, int) and not isinstance(k, bool) and -2146826290 < k < -2146826240]
    return out
if [sh.Name for sh in w.Worksheets if sh.Name == 'Cable Clearance'] == []: bad.append('Cable Clearance sheet missing')
err = errors('as delivered')
compare(P0, 'as delivered')
if '--save' in sys.argv: w.Worksheets('Summary').Activate(); w.Save()
def change(**k):
    P = dict(P0)
    for a, v in k.items(): w.Worksheets('Input').Range('in_'+a).Value = v; P[a] = v
    return P
def trial(**k):
    s = w.Worksheets('Sections')
    for a, v in k.items(): s.Cells(km['K'][a], 9).Value = v
trial(D=1.55, bt=.85, bb=.8, tb=.25, bw=.35, tf=.2, fck=50, n1=3, n2=1, ns=11); w.Worksheets('Input').Range('in_sel').Value = 6; x.Calculate(); compare(P0, 'my trial changed')
trial(n1=4, n2=0, ns=12); P = change(SV=1, dist=2, strict=0, t1=21, RH=55, slip=8, twc=.08, fcks=40, jack=.72, gc=26, t3=70); x.Calculate(); compare(P, 'inputs changed')
trial(D=1.45, bt=.85, bb=.8, tb=.2, n1=3, n2=1); P = change(SV=1, dist=1, tgon=0, dson=0, slip=60, ts=.24, basis=2); x.Calculate(); P = dict(P, twc=.08, fcks=40, jack=.72, gc=26, t3=70, t1=21, RH=55, strict=0); compare(P, 'draw-in to midspan')
trial(D=1.65, bt=1.0, bb=.95, tb=.3, bw=.3, tf=.2, n1=3, n2=2, ns=19); P = change(SV=0, dist=1, tgon=1, dson=1, slip=6, ts=.22, basis=1); x.Calculate(); P = dict(P, twc=.08, fcks=40, jack=.72, gc=26, t3=70, t1=21, RH=55, strict=0); compare(P, '19-strand cables')
trial(D=1.55, bt=.85, bb=.8, tb=.2, bw=.35, n1=4, n2=1, ns=12); x.Calculate(); compare(P, 'anchors in pairs')
trial(bb=.65, n1=8, n2=1); x.Calculate(); print('cables that do not fit give:', w.Worksheets('Sections').Cells(km['K']['wall'], 9).Value)
P = change(ts=.24); x.Calculate(); print('stale flag after slab change:', w.Worksheets('Load Sharing').Range('B4').Value); err += errors('changed inputs'); w.Close(False)
print('compared', nc, 'values; largest difference %.5f %s' % worst); print('error cells:', err[:10] or 'none'); print('DIFFERENCES:' if bad or err else 'PASS: Excel = engine', len(bad)+len(err)); [print('  ', b) for b in bad[:25]]
