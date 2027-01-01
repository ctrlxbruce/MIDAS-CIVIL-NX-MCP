"""Prints the IRC check of one girder design as JSON. Started by the MCP server; uses psc_engine.py and make_mct.py of the PSC Section Optimizer."""
import argparse, contextlib, io, json, os, sys
sys.path.insert(0, os.getcwd())
if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--span', type=float); a.add_argument('--width', type=float); a.add_argument('--n', type=int); a.add_argument('--sv', type=int); a.add_argument('--option', type=int); a.add_argument('--depth', type=float); a.add_argument('--strands', type=int); a.add_argument('--optimised', action='store_true'); a.add_argument('--shape', default='wide')
    a.add_argument('--book'); a.add_argument('--out'); a.add_argument('--force', action='store_true'); a.add_argument('--set', action='append', default=[]); o = a.parse_args(); log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            from make_mct import pick, judge
            from psc_engine import evaluate, INPUTS
            from run_jobs import clean
            P, s, cab, DF = pick(o); q = evaluate(P, s, cab, DF); ref = not P['strict']; fail = judge(P if P.get('row') or not ref else dict(P, row=.1), s, cab, q); w = (q.get('w') or [None])[0]; q = clean(q)
    except SystemExit as e: sys.exit((log.getvalue()+'\n'+str(e)).strip())
    print('JSON:'+json.dumps({'passed': not fail, 'failed_checks': fail, **({'girder': 'girder of the 30 m reference file' if P.get('row') else 'wide bulb, fitted to the span', 'tension': 'allowed in the frequent and rare combinations as in the reference model; the crack width is checked instead, limit 0.2 mm', 'crack_width_mm': None if w is None or w > 9 else round(float(w), 3)} if ref else {}), 'span_m': P['Lee'], 'deck_width_m': P['B'], 'girders': P['n'], 'special_vehicle': bool(P['SV']), 'section_m': s, 'cables': cab, 'span_depth': q.get('ratio'),
        'inputs_still_assumed': [{'input': k, 'value': P.get(k), 'unit': v[1], 'meaning': v[2]} for g in INPUTS.values() for k, v in g.items() if 'ASSUMED' in str(v[3]).upper()], 'live_load_deflection_mm': q.get('defl'), 'checks': [{'check': k, 'ok': bool(v[0]), 'value': v[1], 'limit': v[2], 'more': v[3:]} for k, v in q.get('chk', {}).items()]}))
