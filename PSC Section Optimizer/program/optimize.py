"""python optimize.py              read Input of PSC_Section_Optimization.xlsx, search again, write the workbook
python optimize.py --span 36 --n 3 --width 8.4 --sv 1 --out Bridge_36m.xlsx     any input can be set: --set ts=0.24 --set fcks=40
--no-spans leaves the Other Spans table out (faster). The old workbook is kept as *_previous.xlsx."""
import argparse, json, os, shutil, sys, time
from psc_engine import INPUTS, defaults
from run_jobs import run, best, girder_counts, clean
TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def stop(m): print('\nSTOPPED: '+m); sys.exit(1)
def read(path):
    import openpyxl
    P = defaults(); X = {}; w = openpyxl.load_workbook(path, data_only=True)
    for k, d in w.defined_names.items():
        if k.startswith('in_'):
            v = w['Input'][d.attr_text.split('!')[1].replace('$', '')].value
            if k[3:] in P:
                if not isinstance(v, (int, float)): stop('Input cell for "%s" is empty or not a number' % k[3:])
                P[k[3:]] = v
            else: X[k[3:]] = v
    return P, X
def nums(t): return [float(x) for x in str(t).replace(' ', '').split(',') if x]
def valid(P):
    for k, lo, hi in (('Lee',12,50),('B',5,30),('n',2,12),('rmin',10,30),('rmax',10,30),('ts',.15,.35),('fcks',25,60),('jack',.5,.8)):
        if not lo <= P[k] <= hi: stop('%s = %s is outside %g to %g, the range this tool was made for' % (k, P[k], lo, hi))
    if P['B']-2*P['kb'] < 5.3-1e-9: stop('carriageway %.2f m is below 5.3 m: IRC:6 Table 6 then asks for one Class A lane plus 500 kg/m2 on the rest, which this tool does not do' % (P['B']-2*P['kb']))
    if P['rmin'] > P['rmax']: stop('rmin is larger than rmax')
    if P['basis'] not in (1,2) or P['dist'] not in (1,2): stop('basis and dist must be 1 or 2')
def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--span', type=float); a.add_argument('--width', type=float); a.add_argument('--n'); a.add_argument('--sv', type=int); a.add_argument('--spans'); a.add_argument('--no-spans', action='store_true'); a.add_argument('--set', action='append', default=[]); a.add_argument('--out', default='PSC_Section_Optimization.xlsx'); a.add_argument('--workers', type=int)
    o = a.parse_args(); out = o.out if os.path.isabs(o.out) else os.path.join(TOP, o.out); std = os.path.join(TOP, 'PSC_Section_Optimization.xlsx')
    P, X = read(std) if os.path.exists(std) else (defaults(), {}); X.setdefault('spans', '20,25,30,35,40,45'); X.setdefault('counts', '3,4')
    for k, v in (('Lee', o.span), ('B', o.width), ('SV', o.sv)):
        if v is not None: P[k] = v
    for s in o.set:
        k, v = s.split('=');
        if k not in P: stop('unknown input '+k)
        P[k] = float(v)
    if o.n: X['counts'] = o.n
    if o.spans: X['spans'] = o.spans
    cnt = lambda p: girder_counts(p) if str(X['counts']).strip().upper() == 'AUTO' else [int(v) for v in nums(X['counts'])]
    P['n'] = int(P['n']); valid(P); t = time.time(); cases = [dict(P, n=n) for n in cnt(P)]
    if not o.no_spans: cases += [dict(P, Lee=L, n=n, SV=sv) for L in nums(X['spans']) for n in cnt(P) for sv in (0, 1) if (L, sv) != (P['Lee'], P['SV'])]
    for c in cases: valid(c)
    print('Searching %d cases x 5 depths ...' % len(cases), flush=True); r = run(cases, o.workers); al = [(c, r[i]) for i, c in enumerate(cases)]
    try: open(out, 'r+b').close() if os.path.exists(out) else None
    except OSError: stop('close %s in Excel first; nothing was written' % os.path.basename(out))
    finish(P, X, al, out); print('%.0f s' % (time.time()-t))
def finish(P, X, al, out):
    from build_workbook import build
    al = clean(al); here = [(c, best(q), q) for c, q in al if c['Lee'] == P['Lee'] and c['SV'] == P['SV'] and c['B'] == P['B']]; ok = [h for h in here if h[1]]
    if not ok: 
        for c, _, q in here: print(c['n'], 'girders:', [(d['D'], d['fail']) for d in q])
        stop('no section passed at this span; widen the depth range, add girders or raise the grade limits in SPACE / LONG (psc_engine.py)')
    c, b, q = min(ok, key=lambda h: h[1]['cost']*h[0]['n']); P = dict(P, n=c['n'])
    if os.path.exists(out): shutil.copy2(out, out[:-5]+'_previous.xlsx')
    k = build(P, q, sorted([(c, best(q), q) for c, q in al], key=lambda h: (h[0]['Lee'], h[0]['SV'], h[0]['n'])), out, X)
    rd = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results'); os.makedirs(rd, exist_ok=True); json.dump(dict(P=P, options=q, rows=k, others=[(c, dict((v, best(q)[v]) for v in ('s','cab','DF','cost','D')) if best(q) else None) for c, q in al]), open(os.path.join(rd, os.path.basename(out)[:-5]+'.json'), 'w'))   # read by verify.py and make_mct.py
    s = b['s']; print('\nBEST: %d girders, depth %.2f m (span/%.1f), top flange %.3f, bulb %.3f x %.3f, web %.3f, M%d, cables %d + %d of %d strands' % (c['n'], b['D'], b['ratio'], s['bt'], s['bb'], s['tb'], s['bw'], s['fck'], b['cab']['n1'], b['cab']['n2'], b['cab']['ns'])); print('DONE: '+out)
if __name__ == '__main__': main()
