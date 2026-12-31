"""10 m beam with a known answer: the first thing to run on real Civil NX. Idea and values from the BridgeNX package; hand answers PL/4 and PL^3/48EI."""
import math, os, time
from midas_client import MidasError, shape
T = {'NODE': {str(i+1): {'X': 5*i, 'Y': 0, 'Z': 0} for i in range(3)},
     'MATL': {'1': {'TYPE': 'CONC', 'NAME': 'Beam', 'HE_SPEC': 0, 'HE_COND': 0, 'DAMP_RAT': .05, 'PARAM': [{'P_TYPE': 2, 'ELAST': 30e6, 'POISN': .2, 'THERMAL': 1e-5, 'DEN': 25, 'MASS': 0}]}},
     'SECT': {'1': {'SECTTYPE': 'DBUSER', 'SECT_NAME': 'Test', 'SECT_BEFORE': {'SHAPE': 'SB', 'DATATYPE': 2, 'SECT_I': {'vSIZE': [.6, .3]}, 'OFFSET_PT': 'CC', 'USE_SHEAR_DEFORM': False, 'USE_WARPING_EFFECT': False}}},
     'ELEM': {str(i): {'TYPE': 'BEAM', 'MATL': 1, 'SECT': 1, 'NODE': [i, i+1], 'ANGLE': 0} for i in (1, 2)},
     'CONS': {'1': {'ITEMS': [{'ID': 1, 'GROUP_NAME': '', 'CONSTRAINT': '1111000'}]}, '3': {'ITEMS': [{'ID': 1, 'GROUP_NAME': '', 'CONSTRAINT': '0110000'}]}},
     'STLD': {'1': {'NAME': 'Point', 'TYPE': 'D', 'DESC': ''}},
     'CNLD': {'2': {'ITEMS': [{'ID': 1, 'LCNAME': 'Point', 'GROUP_NAME': '', 'FX': 0, 'FY': 0, 'FZ': -100, 'MX': 0, 'MY': 0, 'MZ': 0}]}}}
HAND = {'reaction node 1 (kN)': 50, 'reaction node 3 (kN)': 50, 'largest moment (kNm)': 250, 'middle DZ (m)': -100*10**3/(48*30e6*.3*.6**3/12)}

def run(m, work):
    os.makedirs(work, exist_ok=True); tag = time.strftime('%Y%m%d-%H%M%S'); st = m.status(); o = {}
    def save(n):
        f = os.path.join(work, n); m.call('POST', '/doc/SAVEAS', {'Argument': f}, 600)
        for _ in range(20):
            if os.path.isfile(f) and os.path.getsize(f): return f
            time.sleep(.25)
        raise MidasError('MIDAS gave no error, but the file is not there: %s. Civil NX must run on this PC. Stopped.' % f)
    if st['Node'] or st['Element']: o['backup_of_open_model'] = save('backup_%s.mcb' % tag)
    m.call('POST', '/doc/NEW', {'Argument': {}}, 600); o['file'] = save('benchmark_%s.mcb' % tag)
    m.call('PUT', '/db/UNIT', {'Assign': {'1': {'FORCE': 'KN', 'DIST': 'M'}}})
    for n, r in T.items():
        m.call('POST', '/db/'+n, {'Assign': r}); d = differences(r, m.table(n))
        if d: raise MidasError('%s in MIDAS is not what was sent: %s. No analysis was started.' % (n, '; '.join(d[:5])))
    m.call('POST', '/doc/SAVE', {'Argument': {}}, 600); m.analyse(timeout=1200)
    def col(kind, name, nums):
        d = m.call('POST', '/post/TABLE', {'Argument': {'TABLE_NAME': 'SS_Table', 'TABLE_TYPE': kind, 'UNIT': {'FORCE': 'kN', 'DIST': 'm'}, 'STYLES': {'FORMAT': 'Fixed', 'PLACE': 10}, 'NODE_ELEMS': {'KEYS': nums}, 'LOAD_CASE_NAMES': ['Point(ST)']}}); t = shape(d)
        try: h = [heading(x) for x in t['HEAD']]; k = h.index('elem' if kind == 'BEAMFORCE' else 'node'); return [(int(float(r[k])), float(r[h.index(name)])) for r in t['DATA']]
        except (TypeError, KeyError, ValueError, IndexError): raise MidasError('The table %s has another form than the manual shows: %s' % (kind, str(d)[:600]))
    R = dict(col('REACTIONG', 'fz', [1, 3])); M = [v for _, v in col('BEAMFORCE', 'moment-y', [1, 2])]; D = dict(col('DISPLACEMENTG', 'dz', [2]))
    got = {'reaction node 1 (kN)': R.get(1), 'reaction node 3 (kN)': R.get(3), 'largest moment (kNm)': max(map(abs, M), default=None), 'middle DZ (m)': D.get(2)}
    o['compare'] = [{'item': k, 'hand': v, 'midas': got[k], 'ok': got[k] is not None and math.isclose(got[k], v, rel_tol=.005)} for k, v in HAND.items()]; o['passed'] = all(x['ok'] for x in o['compare'])
    o['note'] = 'Within 0.5 % means the connection, units, loads, analysis and result reading work. It says nothing about prestress, stages or moving loads.'; return o

def heading(x): return ''.join(str(x).lower().split('(')[0].split())
def empty(v): return v is None or v is False or v == '' or v == [] or v == {} or v == 0          # MIDAS leaves such values out when it gives a record back
CREATEONLY = {'CALC_OPT'}                              # used once while a section is made, never given back
def differences(sent, model, at=''):
    """Everything that was sent and is not the same in the model, also inside lists."""
    if isinstance(sent, dict):
        if not isinstance(model, dict): return ['%s: not in the model' % (at or 'record')]
        if sent.get('USE_J_END') is False: sent = {k: v for k, v in sent.items() if k != 'J_END'}          # one distance for the whole beam: the second value has no meaning
        return [x for k, v in sent.items() for x in (([] if empty(v) or k in CREATEONLY else [('%s %s: not in the model' % (at, k)).strip()]) if k not in model else differences(v, model[k], ('%s %s' % (at, k)).strip()))]
    if isinstance(sent, list):
        if not isinstance(model, list) or len(model) < len(sent): return ['%s: list is shorter in the model' % at]
        more = ['%s: the model has %d more lines than were sent' % (at, len(model)-len(sent))] if at.split()[-1:] == ['ITEMS'] and len(model) > len(sent) else []
        return more+[x for i, v in enumerate(sent) for x in differences(v, model[i], '%s[%d]' % (at, i))]
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    same = math.isclose(sent, model, rel_tol=1e-5, abs_tol=1e-9) if num(sent) and num(model) else sent == model or sent is None and empty(model) or at.endswith('CODE') and str(sent).upper() == str(model).upper()
    return [] if same else ['%s: sent %s, model has %s' % (at, sent, model)]
