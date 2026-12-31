"""Runs the design and rating of MIDAS that the official API offers, reads its tables and sorts out what is not OK."""
import re
import analysis
from core import *
from results import num
RC = {'AASHTO-LRFD24': 'AASHTO-LRFD24', 'AASHTO-LRFD20': 'AASHTO-LRFD20', 'KDS-41-20-2022': 'KDS 41 20 : 2022'}; PSC = {'AASHTO-LRFD24': 'AASHTO-LRFD24'}; MEMBER = {'beam': 'B', 'column': 'C', 'plate_beam': 'PB', 'plate_column': 'PC'}
NOIRC = 'This is a check to %s, not to an Indian code. The official API runs no IRC design. For IRC:112 set the code with midas_design_code, run the design in the Civil NX window and export its report (midas_gui_bridge can help).'
def setcode(m, path, name):
    """The design code of the model; changes it only if it is another one"""
    try: r = m.call('GET', path)
    except MidasUnknownState: raise
    except MidasError: r = {}
    now = next((q.get('DGNCODE') for v in (r or {}).values() if isinstance(v, dict) for q in v.values() if isinstance(q, dict)), None)
    if now != name: m.call('PUT', path, {'Assign': {'1': {'DGNCODE': name}}})
    return {'design_code_before': now, 'design_code': name}
def perform(m, path, body):
    r = m.call('POST', path, {'Argument': body}, 3600); t = str(r)
    if re.search(r"'SUCCESS': False|'(?:RESULT|message)': '[^']*(?:fail|error|not )", t, re.I): raise MidasError('MIDAS did not run the design: '+t[:600])
    return t[:300]
def sort_out(H, D, keep=25):
    """Counts the rows that are not OK. A row without a clear OK is never counted as passed."""
    k = next((i for i, h in enumerate(H) if h.upper() in ('CHK', 'CHECK')), None); R = [i for i, h in enumerate(H) if re.match(r'Rat(_|io|Pc)', h) ]; F = [i for i, h in enumerate(H) if re.search('RatingFactor', h)]; o = {'rows': len(D)}; bad = []
    for r in D:
        c = str(r[k]).strip().upper() if k is not None else None; ng = c is not None and c != 'OK'
        if k is None: ng = any((num(r[i]) or 0) > 1 for i in R) or any(num(r[i]) is not None and num(r[i]) < 1 for i in F)
        if ng: bad.append(r)
    if k is None and not R and not F: o['result'] = 'NO CHECK COLUMN: values only'
    else: o.update(not_ok=len(bad), result='all rows OK' if not bad else 'NOT OK')
    w = lambda i, pick: next(({'value': num(r[i]), 'row': dict(zip(H, r))} for r in [pick([q for q in D if num(q[i]) is not None], key=lambda q: num(q[i]))]), None) if any(num(q[i]) is not None for q in D) else None
    if R: o['highest_ratio'] = {H[i]: w(i, max) for i in R}
    if F: o['lowest_rating_factor'] = {H[i]: w(i, min) for i in F}
    o['first_rows_not_ok'] = [dict(zip(H, r)) for r in bad[:keep]]; return o
def tables(m, path, L, save):
    """L = [(name, request)]"""
    o = {}; bad = []
    for n, a in L:
        try: H, D, _ = analysis.raw(m, a, path)
        except MidasUnknownState: raise
        except MidasError as e: o[n] = {'result': 'NOT READ', 'why': str(e)}; bad.append('%s was not read' % n); continue
        o[n] = dict(sort_out(H, D), csv=save(re.sub(r'\W+', '_', n), H, D))
        if o[n].get('not_ok'): bad.append('%s: %d rows not OK' % (n, o[n]['not_ok']))
    return o, bad
def excel(m, path, folder, name, **more):
    r = m.call('POST', path, {'Argument': dict({'EXPORT_PATH': os.path.join(folder, ''), 'OUTPUT_NAME': name}, **more)}, 1800); f = analysis_find(r, 'FILE_PATH')
    if analysis_find(r, 'SUCCESS') is False: return {'state': 'NOT MADE', 'midas_said': str(analysis_find(r, 'MESSAGE') or r)[:500]}
    f = f or os.path.join(folder, name+'.xlsx'); return {'file': f, 'state': 'made' if os.path.isfile(f) else 'MIDAS said it was made, but the file is not there', 'made_by': 'MIDAS'}
def analysis_find(d, k):
    if not isinstance(d, dict): return None
    return d[k] if k in d else next((v for v in (analysis_find(x, k) for x in d.values()) if v is not None), None)
