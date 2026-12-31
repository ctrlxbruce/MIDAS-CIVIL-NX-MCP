"""Prints the IRC check of one girder design as JSON. Started by the MCP server; uses psc_engine.py and make_mct.py of the PSC Section Optimizer."""
import argparse, contextlib, io, json, os, sys
sys.path.insert(0, os.getcwd())
if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--span', type=float); a.add_argument('--width', type=float); a.add_argument('--n', type=int); a.add_argument('--sv', type=int); a.add_argument('--option', type=int)
    a.add_argument('--book'); a.add_argument('--out'); a.add_argument('--force', action='store_true'); a.add_argument('--set', action='append', default=[]); o = a.parse_args(); log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            from make_mct import pick
            from psc_engine import evaluate, INPUTS
            from run_jobs import clean
            P, s, cab, DF = pick(o); q = clean(evaluate(P, s, cab, DF))
    except SystemExit as e: sys.exit((log.getvalue()+'\n'+str(e)).strip())
    print('JSON:'+json.dumps({'passed': q['ok'], 'failed_checks': q['fail'], 'span_m': P['Lee'], 'deck_width_m': P['B'], 'girders': P['n'], 'special_vehicle': bool(P['SV']), 'section_m': s, 'cables': cab, 'span_depth': q.get('ratio'),
        'inputs_still_assumed': [{'input': k, 'value': P.get(k), 'unit': v[1], 'meaning': v[2]} for g in INPUTS.values() for k, v in g.items() if 'ASSUMED' in str(v[3]).upper()], 'live_load_deflection_mm': q.get('defl'), 'checks': [{'check': k, 'ok': bool(v[0]), 'value': v[1], 'limit': v[2], 'more': v[3:]} for k, v in q.get('chk', {}).items()]}))
